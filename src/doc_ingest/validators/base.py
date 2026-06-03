"""검증기 인터페이스 + 공통 결과 타입.

도메인 규칙(예: 법령 조문 번호 연속성)은 각 프로젝트가 Validator 를
구현해 extract(validators=[...]) 로 주입한다. 라이브러리는 법령을 모른다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from doc_ingest.models import ExtractResult


@dataclass
class ValidationReport:
    """검증 결과. score 는 0~1 의 추출 신뢰도."""

    ok: bool
    issues: list[str] = field(default_factory=list)
    score: float = 1.0

    def to_dict(self) -> dict:
        return {"ok": self.ok, "issues": self.issues, "score": self.score}


@runtime_checkable
class Validator(Protocol):
    name: str

    def validate(self, result: ExtractResult) -> ValidationReport: ...
