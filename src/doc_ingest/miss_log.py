"""검증 실패/저신뢰 케이스 적재.

자동 채점에서 떨어진 문서를 JSONL 로 남겨, 나중에 골라 픽스처로 박제한다.
이것이 "데이터를 쌓아 효율을 극대화"하는 축적 루프의 입구다.
경로는 DOC_INGEST_MISS_LOG 환경변수로 바꿀 수 있다.
"""
from __future__ import annotations

import json
import os

from doc_ingest.models import ExtractResult


def _log_path() -> str:
    return os.environ.get(
        "DOC_INGEST_MISS_LOG",
        os.path.join(os.getcwd(), ".doc_ingest_misses.jsonl"),
    )


def record(result: ExtractResult, failures: list) -> None:
    """검증 실패 건을 JSONL 한 줄로 적재한다.

    failures: [(validator_name, ValidationReport), ...]
    """
    entry = {
        "path": result.path,
        "strategy": result.strategy,
        "route": result.route.value,
        "block_count": len(result.blocks),
        "failures": {name: rep.issues for name, rep in failures},
    }
    path = _log_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
