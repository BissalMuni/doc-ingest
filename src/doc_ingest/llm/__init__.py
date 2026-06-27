"""LLM 후처리 — Claude Code CLI(`claude -p`)로 추출/프롬프트 제안.

Anthropic API 키·과금 대신 로컬에 로그인된 **Claude Code CLI(Max 구독)**를
서브프로세스로 호출한다. 키 관리가 없고, OAuth 인증을 그대로 쓴다.

- `ClaudeCLI` : `claude -p --output-format json` 러너 (모델/타임아웃 설정).
- `make_extract_fn` / `make_propose_fn` : Path A 최적화 루프에 주입할 함수 팩토리.
- `LLMPostProcessStrategy` : 찾은 best 프롬프트를 production 파이프라인에 등록할
  전략(외부엔진 1차 추출 → LLM 후처리).
"""
from doc_ingest.llm.claude_cli import ClaudeCLI, ClaudeCLIError
from doc_ingest.llm.postprocess import (
    LLMPostProcessStrategy,
    extract_with_prompt,
    make_extract_fn,
    make_propose_fn,
)

__all__ = [
    "ClaudeCLI",
    "ClaudeCLIError",
    "make_extract_fn",
    "make_propose_fn",
    "extract_with_prompt",
    "LLMPostProcessStrategy",
]
