"""Path A 최적화 루프 드라이버 테스트 (모의 extract/propose 로 루프 로직 검증)."""
from doc_ingest import RewardWeights, Sample, evaluate, optimize_prompt
from doc_ingest.models import Block, ExtractResult, Route


def _result(text):
    return ExtractResult(
        path="x",
        strategy="mock",
        route=Route.TEXT_LAYER,
        blocks=[Block(kind="paragraph", text=text, page_no=1)],
    )


GOLD = _result("a b c")


def _samples(n, name_prefix):
    return [Sample(path=f"{name_prefix}{i}.pdf", reference=GOLD, name=f"{name_prefix}{i}") for i in range(n)]


# 프롬프트가 "good" 이면 정답과 같은 텍스트, 아니면 엉뚱한 텍스트를 낸다.
def _extract(prompt, path):
    return _result("a b c") if prompt == "good" else _result("z z z")


def test_evaluate_perfect_prompt_scores_one():
    rep = evaluate("good", _samples(3, "t"), _extract)
    assert rep.mean == 1.0
    assert len(rep.per_sample) == 3


def test_evaluate_bad_prompt_scores_low():
    rep = evaluate("bad", _samples(3, "t"), _extract)
    # 텍스트 축은 0 (구조·표 축은 단일 문단이라 일치 → 총점 0.5)
    assert rep.mean < 1.0
    assert all(b.text_f1 == 0.0 for _, b in rep.per_sample)


def test_loop_accepts_when_val_improves():
    # 첫 제안에서 "good" 을 내놓는 proposer → 채택되어야 함
    def propose(prompt, feedback):
        return "good"

    res = optimize_prompt(
        "bad",
        _samples(2, "tr"),
        _samples(2, "va"),
        extract_fn=_extract,
        propose_fn=propose,
        patience=3,
    )
    assert res.best_prompt == "good"
    assert res.best_val == 1.0
    assert res.rounds[0].accepted is True


def test_early_stopping_when_no_improvement():
    # 늘 똑같이 나쁜 프롬프트만 제안 → val 안 오름 → patience 후 정지
    def propose(prompt, feedback):
        return "still_bad"

    res = optimize_prompt(
        "bad",
        _samples(2, "tr"),
        _samples(2, "va"),
        extract_fn=_extract,
        propose_fn=propose,
        patience=3,
        max_rounds=50,
    )
    assert res.best_prompt == "bad"  # 초기값 유지
    assert res.stopped_early is True
    assert len(res.rounds) == 3  # patience 만큼만 돌고 멈춤


def test_overfit_note_when_train_up_val_flat():
    # train 에서만 점수가 오르고 val 은 그대로인 후보 → 폐기 + overfit 노트
    train = _samples(1, "tr")
    val = _samples(1, "va")

    # train 경로만 정답을 내고 val 경로는 항상 틀리는 extractor
    def extract(prompt, path):
        if prompt == "memorize" and path.startswith("tr"):
            return _result("a b c")
        return _result("z z z")

    def propose(prompt, feedback):
        return "memorize"

    res = optimize_prompt(
        "bad", train, val, extract_fn=extract, propose_fn=propose, patience=2
    )
    assert res.best_prompt == "bad"
    assert any("overfit" in r.note for r in res.rounds)


def test_independent_fn_lifts_prompt_past_reference_ceiling():
    # 두 프롬프트 모두 레퍼런스를 똑같이(완벽히) 흉내냄 → 흉내 축만으론 동점.
    # 독립 신호(meta 에 새긴 통과 여부)가 "better" 에서만 1 → val 에서 채택.
    def extract(prompt, path):
        r = _result("a b c")  # 텍스트/구조/표 축은 늘 만점
        r.meta["passed"] = prompt == "better"
        return r

    def independent_fn(result):
        return 1.0 if result.meta.get("passed") else 0.0

    def propose(prompt, feedback):
        return "better"

    w = RewardWeights(text=0.5, structure=0.0, table=0.0, independent=0.5)
    res = optimize_prompt(
        "base",
        _samples(2, "tr"),
        _samples(2, "va"),
        extract_fn=extract,
        propose_fn=propose,
        weights=w,
        independent_fn=independent_fn,
        patience=3,
    )
    # 흉내 축만 보면 동점이라 폐기됐겠지만, 독립 신호 덕에 "better" 채택
    assert res.best_prompt == "better"
    assert res.best_val > 0.5


def test_on_round_callback_fires():
    seen = []

    def propose(prompt, feedback):
        return "still_bad"

    optimize_prompt(
        "bad",
        _samples(1, "tr"),
        _samples(1, "va"),
        extract_fn=_extract,
        propose_fn=propose,
        patience=2,
        on_round=seen.append,
    )
    assert len(seen) == 2
