"""ExtractResult ↔ dict/JSON 직렬화.

픽스처(expected.json), 캐시, miss_log 본문 등에 쓰는 가역 변환.
정답지(expected.json)는 이 형식으로 박제한다 — tests/fixtures/pdf/<case>/expected.json.
"""
from __future__ import annotations

import json

from doc_ingest.models import Block, ExtractResult, Route


def block_to_dict(b: Block) -> dict:
    return {
        "kind": b.kind,
        "text": b.text,
        "page_no": b.page_no,
        "bbox": list(b.bbox) if b.bbox is not None else None,
    }


def block_from_dict(d: dict) -> Block:
    bbox = d.get("bbox")
    return Block(
        kind=d["kind"],
        text=d["text"],
        page_no=int(d.get("page_no", 0) or 0),
        bbox=tuple(bbox) if isinstance(bbox, list) and len(bbox) == 4 else None,
    )


def result_to_dict(result: ExtractResult) -> dict:
    return {
        "path": result.path,
        "strategy": result.strategy,
        "route": result.route.value,
        "blocks": [block_to_dict(b) for b in result.blocks],
        "meta": result.meta,
    }


def result_from_dict(data: dict) -> ExtractResult:
    return ExtractResult(
        path=data.get("path", ""),
        strategy=data.get("strategy", ""),
        route=Route(data.get("route", Route.TEXT_LAYER.value)),
        blocks=[block_from_dict(b) for b in data.get("blocks", [])],
        meta=data.get("meta", {}) or {},
    )


def dump_result(result: ExtractResult, path: str) -> None:
    """ExtractResult 를 JSON 파일로 박제한다 (expected.json 생성용)."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result_to_dict(result), f, ensure_ascii=False, indent=2)


def load_result(path: str) -> ExtractResult:
    """JSON 파일에서 ExtractResult 를 복원한다 (expected.json 로더)."""
    with open(path, encoding="utf-8") as f:
        return result_from_dict(json.load(f))
