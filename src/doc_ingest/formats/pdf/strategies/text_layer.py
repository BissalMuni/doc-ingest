"""텍스트 레이어 직접 추출 전략 (PyMuPDF).

가장 빠르고 충실한 경로. 텍스트 레이어가 있는 PDF 에만 적용한다.
구조 복원은 약하므로(문단 단위), 표·다단이 중요하면 opendataloader 가 우선된다.
opendataloader 가 설치 안 된 환경의 폴백 역할도 한다.
"""
from __future__ import annotations

import fitz  # PyMuPDF

from doc_ingest.models import Block, DocProfile, ExtractResult, Route


class TextLayerStrategy:
    name = "text_layer"
    priority = 20  # opendataloader(10) 다음

    def available(self) -> bool:
        return True  # PyMuPDF 는 필수 의존성

    def supports(self, profile: DocProfile) -> bool:
        return profile.route is Route.TEXT_LAYER

    def extract(self, profile: DocProfile) -> ExtractResult:
        doc = fitz.open(profile.path)
        try:
            blocks: list[Block] = []
            for i, page in enumerate(doc):
                for b in page.get_text("blocks"):
                    if len(b) >= 7 and b[6] == 0 and b[4].strip():
                        blocks.append(
                            Block(
                                kind="paragraph",
                                text=b[4].strip(),
                                page_no=i + 1,
                                bbox=(b[0], b[1], b[2], b[3]),
                            )
                        )
            return ExtractResult(
                path=profile.path,
                strategy=self.name,
                route=profile.route,
                blocks=blocks,
            )
        finally:
            doc.close()
