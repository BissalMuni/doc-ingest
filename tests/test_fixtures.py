"""픽스처 케이스 회귀 테스트 — 정답지(expected.json)에 대한 추출 품질 보호.

extract() 가 박제된 정답을 충분히 재현하는지 reward 로 확인한다. 정답지는
"내 현재 최선"이므로, 같은 엔진으로 다시 뽑으면 reward 가 높아야 한다(천장 근처).
"""
import pytest

from conftest import all_case_names, load_case
from doc_ingest import extract, reward


@pytest.mark.parametrize("name", all_case_names())
def test_case_reproduces_expected(name):
    c = load_case(name)
    result = extract(c.pdf_path)
    rep = reward(result, c.expected)
    assert rep.total >= 0.95, f"{name}: 정답지 재현 점수 낮음 {rep.to_dict()}"


def test_at_least_one_fixture_exists():
    assert all_case_names(), "픽스처 케이스가 하나도 없습니다"
