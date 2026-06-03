"""PDF 텍스트 레이어 프로파일링 (PyMuPDF 기반).

페이지별 문자 수와 텍스트 블록 면적 커버리지를 측정해 DocProfile 을 만든다.
이 결과로 라우팅(텍스트레이어 vs 스캔본)을 결정한다.
"""
from __future__ import annotations

import fitz  # PyMuPDF

from doc_ingest.models import DocProfile, PageProfile


def profile_pdf(path: str) -> DocProfile:
    """PDF 를 열어 페이지별 텍스트 진단 결과를 모은다."""
    doc = fitz.open(path)
    try:
        pages: list[PageProfile] = []
        for i, page in enumerate(doc):
            rect = page.rect
            area = (rect.width * rect.height) or 1.0
            text = page.get_text("text").strip()
            # blocks 튜플: (x0, y0, x1, y1, text, block_no, block_type)
            # block_type 0 = 텍스트, 1 = 이미지
            text_area = sum(
                (b[2] - b[0]) * (b[3] - b[1])
                for b in page.get_text("blocks")
                if len(b) >= 7 and b[6] == 0
            )
            pages.append(
                PageProfile(
                    page_no=i + 1,
                    char_count=len(text),
                    coverage=min(text_area / area, 1.0),
                    has_images=bool(page.get_images()),
                )
            )
        return DocProfile(path=path, page_count=len(pages), pages=pages)
    finally:
        doc.close()
