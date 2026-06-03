"""추출 오케스트레이터 — 프로파일 → 전략 선택 → 추출 → (선택)검증.

공개 API 의 진입점. 검증기를 넘기면 결과를 채점하고, 실패 시 miss_log 에
적재해 나중에 픽스처로 만들 수 있게 한다.
"""
from __future__ import annotations

import os

from doc_ingest import miss_log, registry
from doc_ingest.formats.pdf.profiler import profile_pdf
from doc_ingest.models import ExtractResult
from doc_ingest.validators.base import Validator


def extract(
    path: str,
    *,
    validators: list[Validator] | None = None,
    log_misses: bool = True,
) -> ExtractResult:
    """문서를 추출한다. 현재는 PDF 만 지원 (확장자로 디스패치)."""
    ext = os.path.splitext(path)[1].lower()
    if ext != ".pdf":
        raise NotImplementedError(f"아직 지원하지 않는 포맷입니다: {ext}")

    profile = profile_pdf(path)
    strategy = registry.select(profile)
    result = strategy.extract(profile)

    if validators:
        failures = []
        for v in validators:
            report = v.validate(result)
            result.meta.setdefault("validation", {})[v.name] = report.to_dict()
            if not report.ok:
                failures.append((v.name, report))
        # 검증 실패 → 축적 루프의 입구(miss_log)에 적재
        if failures and log_misses:
            miss_log.record(result, failures)

    return result
