"""보상(채점) 함수 테스트."""
import copy

from doc_ingest import RewardWeights, mean_reward, reward, validator_pass_rate
from doc_ingest.models import Block, ExtractResult, Route
from doc_ingest.validators.base import ValidationReport


def _result(blocks):
    return ExtractResult(path="x", strategy="s", route=Route.TEXT_LAYER, blocks=blocks)


def _para(text, kind="paragraph", bbox=None):
    return Block(kind=kind, text=text, page_no=1, bbox=bbox)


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


# --- ③ 블록 정렬 -----------------------------------------------------------

def test_block_alignment_penalizes_scrambled_blocks():
    # 토큰 가방은 같지만 블록 경계가 어긋남 → 정렬 기반은 만점이 아니어야 함
    gold = _result([_para("alpha beta"), _para("gamma delta")])
    scrambled = _result([_para("alpha delta"), _para("gamma beta")])
    w = RewardWeights(text=1.0, structure=0.0, table=0.0)
    assert reward(scrambled, gold, weights=w).text_f1 < 1.0


def test_bbox_iou_breaks_tie_to_correct_block():
    # 같은 텍스트의 두 블록 → bbox 가 가까운 쪽으로 정렬되어 만점
    gold = _result([
        _para("dup", bbox=(0, 0, 10, 10)),
        _para("dup", bbox=(0, 100, 10, 110)),
    ])
    pred = copy.deepcopy(gold)
    w = RewardWeights(text=1.0, structure=0.0, table=0.0)
    assert reward(pred, gold, weights=w).text_f1 == 1.0


def test_table_cell_alignment_scores_partial():
    gold = _result([_para("1 2", kind="cell"), _para("3 4", kind="cell")])
    pred = _result([_para("1 2", kind="cell"), _para("9 9", kind="cell")])
    rep = reward(pred, gold)
    assert 0.0 < rep.table < 1.0


# --- ④ 독립 신호 (천장 뚫기) ----------------------------------------------

class _OkValidator:
    name = "ok"

    def validate(self, result):
        return ValidationReport(ok=True)


class _FailValidator:
    name = "fail"

    def validate(self, result):
        return ValidationReport(ok=False, issues=["nope"])


def test_validator_pass_rate():
    r = _result([_para("x")])
    assert validator_pass_rate(r, []) == 1.0
    assert validator_pass_rate(r, [_OkValidator(), _FailValidator()]) == 0.5
    assert validator_pass_rate(r, [_OkValidator()]) == 1.0


def test_independent_signal_off_by_default():
    pred = _result([_para("a b c")])
    gold = copy.deepcopy(pred)
    # 독립 가중치 0(기본) → independent 인자를 줘도 총점 불변
    base = reward(pred, gold).total
    assert reward(pred, gold, independent=0.0).total == base
    assert reward(pred, gold, independent=1.0).total == base


def test_independent_signal_mixes_when_weighted():
    pred = _result([_para("a b c")])
    gold = copy.deepcopy(pred)  # 세 축 모두 1.0
    w = RewardWeights(text=0.4, structure=0.3, table=0.3, independent=0.0)
    # 위 가중치는 합 1.0, 세 축 만점 → total 1.0
    assert abs(reward(pred, gold, weights=w).total - 1.0) < 1e-9
    # 독립 축을 켜고 신호 0.5 를 주면 그만큼 끌어내린다
    w2 = RewardWeights(text=0.4, structure=0.3, table=0.1, independent=0.2)
    rep = reward(pred, gold, weights=w2, independent=0.5)
    assert rep.independent == 0.5
    assert abs(rep.total - (0.4 + 0.3 + 0.1 + 0.2 * 0.5)) < 1e-9
