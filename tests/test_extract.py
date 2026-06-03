"""end-to-end 추출 테스트 (설치된 전략으로 실제 추출)."""
import fitz

from doc_ingest import extract
from doc_ingest.validators.base import ValidationReport


def _make_pdf(path):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Article 1 Purpose. This is a test.", fontsize=12)
    page.insert_text((72, 100), "Article 2 Definitions follow here.", fontsize=12)
    doc.save(str(path))
    doc.close()


def test_extract_returns_blocks(tmp_path):
    pdf = tmp_path / "s.pdf"
    _make_pdf(pdf)
    result = extract(str(pdf))
    assert result.blocks, "블록이 하나도 안 나오면 추출 실패"
    assert "Article" in result.text


def test_validator_logs_miss(tmp_path, monkeypatch):
    pdf = tmp_path / "s.pdf"
    _make_pdf(pdf)
    log = tmp_path / "misses.jsonl"
    monkeypatch.setenv("DOC_INGEST_MISS_LOG", str(log))

    class AlwaysFail:
        name = "always_fail"

        def validate(self, result):
            return ValidationReport(ok=False, issues=["테스트용 강제 실패"], score=0.0)

    result = extract(str(pdf), validators=[AlwaysFail()])
    assert result.meta["validation"]["always_fail"]["ok"] is False
    assert log.exists(), "검증 실패는 miss_log 에 적재돼야 한다"
