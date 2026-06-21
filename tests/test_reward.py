"""보상(채점) 함수 테스트."""
import copy

from doc_ingest import RewardWeights, mean_reward, reward
from doc_ingest.models import Block, ExtractResult, Route


def _result(blocks):
    return ExtractResult(path="x", strategy="s", route=Route.TEXT_LAYER, blocks=blocks)


def _para(text, kind="paragraph"):
    return Block(kind=kind, text=text, page_no=1)


def test_identical_scores_one():
    r = _result([_para("Article 1 purpose"), _para("Article 2 scope")])
    rep = reward(r, copy.deepcopy(r))
    assert rep.total == 1.0
    assert rep.text_f1 == 1.0
    assert rep.structure == 1.0
    assert rep.table == 1.0


def test_disjoint_text_scores_low():
    pred = _result([_para("completely different words here")])
    gold = _result([_para("Article 1 purpose scope")])
    rep = reward(pred, gold)
    assert rep.text_f1 == 0.0
    # 구조(둘 다 paragraph 1개)는 맞으므로 total 은 0보다 큼
    assert 0.0 < rep.total < 1.0


def test_partial_text_overlap_between_zero_and_one():
    pred = _result([_para("Article 1 purpose")])
    gold = _result([_para("Article 1 scope")])  # 2/3 토큰 겹침
    rep = reward(pred, gold)
    assert 0.0 < rep.text_f1 < 1.0


def test_structure_penalizes_wrong_kind_order():
    pred = _result([_para("a", kind="heading"), _para("b", kind="paragraph")])
    gold = _result([_para("a", kind="paragraph"), _para("b", kind="paragraph")])
    rep = reward(pred, gold)
    assert rep.structure < 1.0


def test_table_axis_detects_missing_table():
    pred = _result([_para("1 2 3", kind="paragraph")])
    gold = _result([_para("1 2 3", kind="table")])
    rep = reward(pred, gold)
    # gold 엔 표가 있는데 pred 엔 없음 → 표 축 0
    assert rep.table == 0.0


def test_weights_sum_into_total():
    pred = _result([_para("Article 1 purpose")])
    gold = _result([_para("Article 1 scope")])
    w = RewardWeights(text=1.0, structure=0.0, table=0.0)
    rep = reward(pred, gold, weights=w)
    assert rep.total == rep.text_f1


def test_mean_reward_averages():
    a = _result([_para("same text")])
    pairs = [(a, copy.deepcopy(a)), (_result([_para("x y")]), _result([_para("p q")]))]
    # 첫 쌍 total=1.0, 둘째 쌍 text=0 이지만 구조 일치 → 평균은 0.5~1.0 사이
    m = mean_reward(pairs)
    assert 0.5 <= m < 1.0
