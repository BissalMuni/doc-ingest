"""프로파일러 라우팅 테스트."""
import fitz

from doc_ingest import Route
from doc_ingest.formats.pdf.profiler import profile_pdf


def _make_text_pdf(path):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Article 1 Purpose. This is a text-layer test.", fontsize=12)
    page.insert_text((72, 100), "Article 2 Definitions follow here for testing.", fontsize=12)
    doc.save(str(path))
    doc.close()


def test_profile_detects_text_layer(tmp_path):
    pdf = tmp_path / "sample.pdf"
    _make_text_pdf(pdf)
    prof = profile_pdf(str(pdf))
    assert prof.page_count == 1
    assert prof.text_page_ratio == 1.0
    assert prof.route is Route.TEXT_LAYER


def test_blank_pdf_is_scanned_route(tmp_path):
    # 텍스트 없는 빈 페이지 → 스캔본으로 라우팅
    pdf = tmp_path / "blank.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(str(pdf))
    doc.close()
    prof = profile_pdf(str(pdf))
    assert prof.route is Route.SCANNED
