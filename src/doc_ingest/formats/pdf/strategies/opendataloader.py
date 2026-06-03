"""opendataloader-pdf 전략 — 텍스트레이어 + OCR + 구조를 한 번에.

한컴 오픈소스(Apache 2.0). 로컬 CPU 에서 동작하며 표·다단·읽기순서를
복원한 트리형 JSON 을 만든다. 스캔본은 hybrid 모드 내장 OCR 로 처리한다.
이 프로젝트의 1순위 전략.

convert() 는 반환값 없이 output_dir 에 JSON 파일을 쓰므로, 임시 폴더에
생성한 뒤 다시 읽어 Block 목록으로 평탄화한다.
"""
from __future__ import annotations

import glob
import json
import os
import tempfile

from doc_ingest.models import Block, DocProfile, ExtractResult, Route


class OpenDataLoaderStrategy:
    name = "opendataloader"
    priority = 10  # 최우선

    def __init__(self, *, hybrid_ocr: bool = False):
        # hybrid_ocr=True 면 스캔본 페이지에 내장 OCR 적용 (느림)
        self.hybrid_ocr = hybrid_ocr

    def available(self) -> bool:
        try:
            import opendataloader_pdf  # noqa: F401

            return True
        except ImportError:
            return False

    def supports(self, profile: DocProfile) -> bool:
        # 텍스트레이어는 항상 처리, 스캔본은 hybrid_ocr 가 켜졌을 때만
        if profile.route is Route.TEXT_LAYER:
            return True
        return self.hybrid_ocr

    def extract(self, profile: DocProfile) -> ExtractResult:
        import opendataloader_pdf

        with tempfile.TemporaryDirectory() as out:
            kwargs = {
                "input_path": profile.path,
                "output_dir": out,
                "format": "json",
                "quiet": True,
            }
            if profile.route is Route.SCANNED and self.hybrid_ocr:
                kwargs["hybrid"] = "docling-fast"  # 내장 OCR 하이브리드
            opendataloader_pdf.convert(**kwargs)

            files = glob.glob(os.path.join(out, "**", "*.json"), recursive=True)
            if not files:
                raise RuntimeError("opendataloader 가 JSON 을 생성하지 않았습니다")
            with open(files[0], encoding="utf-8") as f:
                data = json.load(f)

        blocks: list[Block] = []
        _flatten(data.get("kids", []), blocks)
        return ExtractResult(
            path=profile.path,
            strategy=self.name,
            route=profile.route,
            blocks=blocks,
            meta={k: data.get(k) for k in ("number of pages", "title", "author")},
        )


def _flatten(nodes: list, out: list[Block]) -> None:
    """opendataloader 트리(JSON)를 평탄한 Block 목록으로 변환한다.

    노드는 content 와 자식(kids / list items)을 가질 수 있다. 둘 다 처리한다.
    """
    for node in nodes:
        if not isinstance(node, dict):
            continue
        content = (node.get("content") or "").strip()
        bbox = node.get("bounding box")
        if content:
            out.append(
                Block(
                    kind=node.get("type", "unknown"),
                    text=content,
                    page_no=node.get("page number", 0) or 0,
                    bbox=tuple(bbox) if isinstance(bbox, list) and len(bbox) == 4 else None,
                )
            )
        kids = node.get("kids") or node.get("list items") or []
        if kids:
            _flatten(kids, out)
