"""LLM 후처리 레이어 테스트 — 실제 claude CLI 호출 없이 러너/스폰을 주입한다."""
import json

import pytest

from doc_ingest.llm import (
    LLMPostProcessStrategy,
    make_extract_fn,
    make_propose_fn,
)
from doc_ingest.llm.claude_cli import ClaudeCLI, ClaudeCLIError
from doc_ingest.models import Block, DocProfile, ExtractResult, Route
from doc_ingest.optimize import EvalReport
from doc_ingest.reward import RewardBreakdown


def _base_result():
    return ExtractResult(
        path="x.pdf",
        strategy="text_layer",
        route=Route.TEXT_LAYER,
        blocks=[Block(kind="paragraph", text="raw text", page_no=1)],
        meta={"k": "v"},
    )


# --- ClaudeCLI 러너 (spawn 주입) ------------------------------------------

def test_claude_cli_builds_command_and_parses_result():
    seen = {}

    def fake_spawn(cmd, stdin, timeout):
        seen["cmd"] = cmd
        seen["stdin"] = stdin
        return 0, json.dumps({"subtype": "success", "result": "hello"}), ""

    cli = ClaudeCLI(model="sonnet", _spawn=fake_spawn)
    out = cli.run("do it", system="be brief")

    assert out == "hello"
    assert seen["stdin"] == "do it"
    assert seen["cmd"][:4] == ["claude", "-p", "--output-format", "json"]
    assert "--model" in seen["cmd"] and "sonnet" in seen["cmd"]
    assert "--system-prompt" in seen["cmd"] and "be brief" in seen["cmd"]
    assert "--bare" not in seen["cmd"]  # Max OAuth 인증 보호


def test_claude_cli_raises_on_nonzero_exit():
    def fake_spawn(cmd, stdin, timeout):
        return 1, "", "boom"

    with pytest.raises(ClaudeCLIError, match="비정상 종료"):
        ClaudeCLI(_spawn=fake_spawn).run("x")


def test_claude_cli_raises_on_error_result():
    def fake_spawn(cmd, stdin, timeout):
        return 0, json.dumps({"is_error": True, "result": "nope"}), ""

    with pytest.raises(ClaudeCLIError):
        ClaudeCLI(_spawn=fake_spawn).run("x")


# --- make_extract_fn -------------------------------------------------------

def test_make_extract_fn_refines_base_into_result():
    captured = {}

    def runner(prompt, system=None):
        captured["prompt"] = prompt
        return json.dumps(
            {"blocks": [{"kind": "heading", "text": "Title", "page_no": 1, "bbox": None}]}
        )

    fn = make_extract_fn(runner=runner, base_extract=lambda path: _base_result())
    result = fn("정리하라", "x.pdf")

    assert [b.text for b in result.blocks] == ["Title"]
    assert result.blocks[0].kind == "heading"
    assert result.strategy == "llm:text_layer"
    assert result.meta["base_strategy"] == "text_layer"
    # 최적화 대상 프롬프트와 raw 블록이 함께 전달됐는지
    assert "정리하라" in captured["prompt"]
    assert "raw text" in captured["prompt"]


def test_make_extract_fn_strips_code_fence():
    def runner(prompt, system=None):
        return '```json\n{"blocks": [{"kind": "p", "text": "ok", "page_no": 1}]}\n```'

    fn = make_extract_fn(runner=runner, base_extract=lambda path: _base_result())
    result = fn("p", "x.pdf")
    assert result.blocks[0].text == "ok"


def test_make_extract_fn_raises_on_garbage():
    def runner(prompt, system=None):
        return "no json here"

    fn = make_extract_fn(runner=runner, base_extract=lambda path: _base_result())
    with pytest.raises(ClaudeCLIError):
        fn("p", "x.pdf")


# --- make_propose_fn -------------------------------------------------------

def test_make_propose_fn_returns_cleaned_prompt_and_sees_worst():
    captured = {}

    def runner(prompt, system=None):
        captured["prompt"] = prompt
        captured["system"] = system
        return "```\n새 프롬프트\n```"

    fn = make_propose_fn(runner=runner, k=2)
    feedback = EvalReport(
        prompt="old",
        mean=0.4,
        per_sample=[
            ("good", RewardBreakdown(total=0.9)),
            ("bad", RewardBreakdown(total=0.1)),
        ],
    )
    new = fn("old", feedback)

    assert new == "새 프롬프트"  # 코드펜스 제거
    assert "bad" in captured["prompt"]  # 최악 사례가 피드백에 포함
    assert "old" in captured["prompt"]  # 현재 프롬프트 포함
    assert captured["system"]  # 메타 시스템 프롬프트 전달


# --- LLMPostProcessStrategy ------------------------------------------------

def test_strategy_postprocesses_base_extract():
    class _Base:
        name = "fake"
        priority = 20

        def available(self):
            return True

        def supports(self, profile):
            return True

        def extract(self, profile):
            return _base_result()

    def runner(prompt, system=None):
        return json.dumps({"blocks": [{"kind": "p", "text": "done", "page_no": 1}]})

    strat = LLMPostProcessStrategy(_Base(), "정리", runner=runner)
    profile = DocProfile(path="x.pdf", page_count=1)

    assert strat.available() is True
    assert strat.supports(profile) is True
    result = strat.extract(profile)
    assert result.blocks[0].text == "done"
    assert result.strategy == "llm:text_layer"
