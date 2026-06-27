"""LLM 후처리 — 외부엔진 1차 추출을 Claude 가 구조화로 다듬는다.

Path A(docs/rl-parsing.md): 외부엔진(opendataloader/text_layer)이 raw 블록을 내고,
*프롬프트*가 그걸 어떻게 정리할지 지시한다. 이 프롬프트를 최적화 루프가 점수로
끌어올린다. 여기서는 그 루프에 주입할 `extract_fn`/`propose_fn` 과, 찾은 best
프롬프트를 production 에 등록할 `LLMPostProcessStrategy` 를 제공한다.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable

from doc_ingest.extract import extract as default_extract
from doc_ingest.formats.pdf.strategies.base import Strategy
from doc_ingest.llm.claude_cli import ClaudeCLI, ClaudeCLIError
from doc_ingest.models import Block, DocProfile, ExtractResult
from doc_ingest.optimize import EvalReport, ExtractFn, ProposeFn
from doc_ingest.serialize import block_to_dict

# runner(prompt, system=...) -> 응답 텍스트. ClaudeCLI.run 이 기본.
Runner = Callable[..., str]

_EXTRACT_CONTRACT = (
    "\n\n---\n"
    "위 지시에 따라 아래 <raw> 블록을 정리하라. 출력은 **JSON 객체 하나만** "
    '("blocks" 배열). 각 원소는 {"kind","text","page_no","bbox"} 이고 '
    "bbox 는 [x0,y0,x1,y1] 또는 null. 설명·코드펜스 없이 JSON 만 출력하라."
)

_PROPOSE_SYSTEM = (
    "너는 PDF 추출 프롬프트를 개선하는 도우미다. 현재 프롬프트와 점수가 낮은 "
    "사례를 보고 **더 일반적인** 개선 프롬프트 하나를 제안하라. 특정 문서를 "
    "암기시키지 말고(과적합 금지) 일반 규칙으로 추상화하라. 출력은 새 프롬프트 "
    "텍스트만 — 설명·머리말·코드펜스 없이."
)


# --- JSON 파싱 -------------------------------------------------------------

def _load_json_object(text: str) -> dict:
    """LLM 응답에서 첫 JSON 객체를 꺼낸다 (```json 펜스/주변 텍스트 허용)."""
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = fence.group(1) if fence else text
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        pass
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(candidate[start : end + 1])
        except json.JSONDecodeError as e:
            raise ClaudeCLIError(f"LLM 출력에서 JSON 을 못 읽음: {text[:200]!r}") from e
    raise ClaudeCLIError(f"LLM 출력에 JSON 객체가 없음: {text[:200]!r}")


def _result_from_llm(data: dict, *, base: ExtractResult) -> ExtractResult:
    """LLM 이 낸 blocks JSON 을 ExtractResult 로 만든다 (base 의 메타 보존)."""
    blocks = []
    for d in data.get("blocks", []):
        bbox = d.get("bbox")
        blocks.append(
            Block(
                kind=str(d.get("kind", "")),
                text=str(d.get("text", "")),
                page_no=int(d.get("page_no", 0) or 0),
                bbox=tuple(bbox) if isinstance(bbox, list) and len(bbox) == 4 else None,
            )
        )
    return ExtractResult(
        path=base.path,
        strategy=f"llm:{base.strategy}",
        route=base.route,
        blocks=blocks,
        meta={**base.meta, "base_strategy": base.strategy},
    )


def _refine(base: ExtractResult, prompt: str, runner: Runner) -> ExtractResult:
    """base(1차 추출)를 프롬프트로 다듬어 새 ExtractResult 를 만든다."""
    raw = json.dumps(
        {"blocks": [block_to_dict(b) for b in base.blocks]}, ensure_ascii=False
    )
    payload = f"{prompt}{_EXTRACT_CONTRACT}\n\n<raw>\n{raw}\n</raw>"
    out = runner(payload)
    return _result_from_llm(_load_json_object(out), base=base)


# --- 최적화 루프 주입용 팩토리 --------------------------------------------

def make_extract_fn(
    *,
    runner: Runner | None = None,
    model: str = "sonnet",
    base_extract: Callable[[str], ExtractResult] = default_extract,
) -> ExtractFn:
    """(prompt, path) → ExtractResult 함수. base_extract 로 1차 추출 후 LLM 다듬기.

    model 기본 'sonnet'(추출은 양 많고 빠름이 유리). runner 를 주면 CLI 대신 쓴다
    (테스트/대체 백엔드용).
    """
    run = runner or ClaudeCLI(model=model).run

    def extract_fn(prompt: str, path: str) -> ExtractResult:
        base = base_extract(path)
        return _refine(base, prompt, run)

    return extract_fn


def make_propose_fn(
    *,
    runner: Runner | None = None,
    model: str = "opus",
    k: int = 3,
) -> ProposeFn:
    """(prompt, feedback) → 새 프롬프트 함수. 점수 낮은 k개 사례를 보고 개선안 제안.

    model 기본 'opus'(프롬프트 추론은 강한 모델이 유리).
    """
    run = runner or ClaudeCLI(model=model).run

    def propose_fn(prompt: str, feedback: EvalReport) -> str:
        msg = _format_feedback(prompt, feedback, k)
        out = run(msg, system=_PROPOSE_SYSTEM)
        return _clean_prompt(out)

    return propose_fn


def _format_feedback(prompt: str, feedback: EvalReport, k: int) -> str:
    lines = [
        "## 현재 프롬프트",
        prompt,
        "",
        f"## 점수 (train 평균 total={feedback.mean:.3f})",
        "낮은 사례일수록 먼저 고쳐야 한다:",
    ]
    for name, b in feedback.worst(k):
        lines.append(
            f"- {name}: total={b.total:.3f} "
            f"(text={b.text_f1:.2f}, structure={b.structure:.2f}, table={b.table:.2f})"
        )
    lines += ["", "위를 개선할 새 프롬프트 하나만 출력하라."]
    return "\n".join(lines)


def _clean_prompt(text: str) -> str:
    """제안 응답에서 코드펜스/주변 공백을 벗긴다."""
    text = text.strip()
    fence = re.match(r"^```[a-zA-Z]*\s*(.*?)\s*```$", text, re.DOTALL)
    if fence:
        return fence.group(1).strip()
    return text


# --- production 등록용 전략 ------------------------------------------------

class LLMPostProcessStrategy:
    """외부엔진 1차 추출 → 고정 프롬프트로 LLM 후처리. (Strategy 프로토콜)

    최적화 루프로 찾은 best 프롬프트를 박아 production 파이프라인에 등록한다:
        registry.select(profile, strategies=[LLMPostProcessStrategy(base, prompt), ...])
    """

    name = "llm_postprocess"

    def __init__(
        self,
        base: Strategy,
        prompt: str,
        *,
        runner: Runner | None = None,
        model: str = "sonnet",
        priority: int = 5,
    ) -> None:
        self.base = base
        self.prompt = prompt
        self.priority = priority
        self._cli = ClaudeCLI(model=model)
        self._run = runner or self._cli.run

    def available(self) -> bool:
        base_ok = self.base.available()
        cli_ok = True if self._run is not self._cli.run else self._cli.available()
        return base_ok and cli_ok

    def supports(self, profile: DocProfile) -> bool:
        return self.base.supports(profile)

    def extract(self, profile: DocProfile) -> ExtractResult:
        return _refine(self.base.extract(profile), self.prompt, self._run)


def extract_with_prompt(
    path: str, prompt: str, *, runner: Runner | None = None, model: str = "sonnet"
) -> ExtractResult:
    """단발 편의 함수: 한 PDF 를 1차 추출 후 주어진 프롬프트로 LLM 다듬기."""
    run = runner or ClaudeCLI(model=model).run
    return _refine(default_extract(path), prompt, run)
