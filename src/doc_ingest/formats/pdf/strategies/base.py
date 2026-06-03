"""추출 전략 인터페이스.

각 전략은 특정 라우트(텍스트레이어/스캔)를 지원하며, DocProfile 을 받아
ExtractResult 를 만든다. 레지스트리가 priority 오름차순으로 supports() 를
물어 첫 번째로 가능한 전략을 고른다.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from doc_ingest.models import DocProfile, ExtractResult


@runtime_checkable
class Strategy(Protocol):
    name: str
    priority: int  # 작을수록 먼저 시도

    def available(self) -> bool:
        """필요한 의존성(외부 패키지 등)이 설치돼 있는가."""
        ...

    def supports(self, profile: DocProfile) -> bool:
        """이 프로파일을 처리할 수 있는가."""
        ...

    def extract(self, profile: DocProfile) -> ExtractResult: ...
