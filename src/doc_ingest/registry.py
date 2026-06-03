"""전략 레지스트리 — 우선순위대로 첫 번째 가능한 전략을 고른다.

여기에 전략을 등록하면 extract() 가 자동으로 라우팅한다. 새 전략(예: 외부
OCR, 비전 LLM)을 추가할 때 default_pdf_strategies() 목록만 늘리면 된다.
"""
from __future__ import annotations

from doc_ingest.formats.pdf.strategies.base import Strategy
from doc_ingest.formats.pdf.strategies.opendataloader import OpenDataLoaderStrategy
from doc_ingest.formats.pdf.strategies.text_layer import TextLayerStrategy
from doc_ingest.models import DocProfile


def default_pdf_strategies() -> list[Strategy]:
    """기본 PDF 전략 목록 (priority 오름차순으로 시도된다)."""
    return [OpenDataLoaderStrategy(), TextLayerStrategy()]


def select(profile: DocProfile, strategies: list[Strategy] | None = None) -> Strategy:
    """프로파일을 처리할 첫 전략을 우선순위(priority 오름차순)대로 고른다."""
    candidates = strategies if strategies is not None else default_pdf_strategies()
    for s in sorted(candidates, key=lambda x: x.priority):
        if s.available() and s.supports(profile):
            return s
    raise RuntimeError(
        f"적용 가능한 전략이 없습니다 (route={profile.route.value}). "
        "스캔본이면 OpenDataLoaderStrategy(hybrid_ocr=True) 가 필요합니다."
    )
