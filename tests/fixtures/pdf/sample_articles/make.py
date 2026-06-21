"""sample_articles 픽스처 생성기 (재현용).

input.pdf 를 만들고, 현재 추출 결과를 expected.json("내 현재 최선" = 정답)으로
박제한다. 정답지를 갱신할 때 이 스크립트를 다시 돌린다.

    python tests/fixtures/pdf/sample_articles/make.py
"""
from __future__ import annotations

import os

import fitz

from doc_ingest import dump_result, extract

HERE = os.path.dirname(os.path.abspath(__file__))

LINES = [
    "Article 1 (Purpose). This Act aims to test the doc-ingest pipeline.",
    "Article 2 (Definitions). The terms used in this Act are as follows.",
    "Article 3 (Scope). This Act applies to all sample documents.",
]


def main() -> None:
    pdf_path = os.path.join(HERE, "input.pdf")
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for line in LINES:
        page.insert_text((72, y), line, fontsize=12)
        y += 28
    doc.save(pdf_path)
    doc.close()

    result = extract(pdf_path)
    # path 는 머신마다 다르므로 케이스 이름으로 고정(이식성)
    result.path = "sample_articles/input.pdf"
    dump_result(result, os.path.join(HERE, "expected.json"))
    print(f"wrote {pdf_path} and expected.json ({len(result.blocks)} blocks)")


if __name__ == "__main__":
    main()
