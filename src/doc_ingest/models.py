"""doc-ingest 공용 데이터 모델.

포맷(PDF/HWP/...)에 독립적인 추출 결과 표현. 모든 전략(strategy)은
ExtractResult 를 반환하고, 검증기(validator)는 이를 채점한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Route(str, Enum):
    """프로파일 결과에 따른 추출 경로."""

    TEXT_LAYER = "text_layer"  # 디지털 텍스트 레이어 존재
    SCANNED = "scanned"  # 스캔본 → OCR 필요


@dataclass
class PageProfile:
    """페이지 1장의 텍스트 레이어 진단 결과."""

    page_no: int
    char_count: int  # 추출된 문자 수
    coverage: float  # 텍스트 블록이 덮는 면적 비율 (0~1)
    has_images: bool


@dataclass
class DocProfile:
    """문서 전체 프로파일 — 라우팅 판단 근거."""

    path: str
    page_count: int
    pages: list[PageProfile] = field(default_factory=list)

    # 페이지를 "텍스트 충분"으로 보는 최소 문자 수
    TEXT_PAGE_MIN_CHARS = 20

    @property
    def text_page_ratio(self) -> float:
        """충분한 텍스트를 가진 페이지의 비율 (0~1)."""
        if not self.pages:
            return 0.0
        rich = sum(1 for p in self.pages if p.char_count >= self.TEXT_PAGE_MIN_CHARS)
        return rich / len(self.pages)

    @property
    def route(self) -> Route:
        """텍스트 페이지가 절반 미만이면 스캔본으로 본다."""
        return Route.TEXT_LAYER if self.text_page_ratio >= 0.5 else Route.SCANNED


@dataclass
class Block:
    """추출된 콘텐츠 한 조각 (문단/표/제목/리스트 항목 등)."""

    kind: str  # opendataloader 의 node type 등
    text: str
    page_no: int
    bbox: tuple[float, float, float, float] | None = None


@dataclass
class ExtractResult:
    """단일 문서 추출 결과."""

    path: str
    strategy: str  # 사용한 전략 이름
    route: Route
    blocks: list[Block] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    @property
    def text(self) -> str:
        """블록을 순서대로 이어붙인 전체 텍스트."""
        return "\n".join(b.text for b in self.blocks if b.text)
