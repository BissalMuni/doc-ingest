"""테스트 공용 헬퍼 — 픽스처 케이스 로더.

tests/fixtures/pdf/<case>/ 는 input.pdf + expected.json("내 현재 최선" = 정답)으로
이뤄진다. load_case 가 (input.pdf 경로, 정답 ExtractResult) 를 함께 돌려준다.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import pytest

from doc_ingest import ExtractResult, load_result

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "pdf")


@dataclass
class Case:
    name: str
    pdf_path: str
    expected: ExtractResult


def load_case(name: str) -> Case:
    case_dir = os.path.join(FIXTURES, name)
    return Case(
        name=name,
        pdf_path=os.path.join(case_dir, "input.pdf"),
        expected=load_result(os.path.join(case_dir, "expected.json")),
    )


def all_case_names() -> list[str]:
    if not os.path.isdir(FIXTURES):
        return []
    return sorted(
        d
        for d in os.listdir(FIXTURES)
        if os.path.isfile(os.path.join(FIXTURES, d, "expected.json"))
    )


@pytest.fixture
def case():
    return load_case
