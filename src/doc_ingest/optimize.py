"""Path A 프롬프트 최적화 루프 — 정답지에 대한 reward 로 프롬프트를 채택/폐기.

라이브러리는 *어떻게 추출하는지*(extract_fn)도, *프롬프트를 어떻게 고치는지*
(propose_fn)도 모른다. validator 처럼 **주입**한다. 이 모듈은 오직 *루프와
과적합 가드*만 책임진다:

- **validation 이 오를 때만 채택** (train 점수에 휘둘리지 않음)
- **early stopping** — val 이 patience 라운드 동안 안 오르면 멈춤
- **train-val 간극 감시** — train↑ & val↓ 면 "외우기 시작" 경고

test 셋은 여기서 *건드리지 않는다*. 끝에 final_test() 로 딱 한 번 본다.
설계 배경: docs/rl-parsing.md
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from doc_ingest.models import ExtractResult
from doc_ingest.reward import RewardBreakdown, RewardWeights, reward

# (prompt, path) -> ExtractResult : 주어진 프롬프트로 한 문서를 추출한다.
ExtractFn = Callable[[str, str], ExtractResult]
# (prompt, feedback) -> 새 프롬프트 : LLM 등이 프롬프트 수정안을 낸다.
ProposeFn = Callable[[str, "EvalReport"], str]
# result -> 0~1 독립 신호 : validator 통과율·다운스트림 성공 등(천장 뚫기용).
IndependentFn = Callable[[ExtractResult], float]


@dataclass
class Sample:
    """한 학습 표본 — 입력 경로 + 정답(레퍼런스)."""

    path: str
    reference: ExtractResult
    name: str = ""


@dataclass
class EvalReport:
    """한 프롬프트를 한 split 에 대해 채점한 결과."""

    prompt: str
    mean: float
    per_sample: list[tuple[str, RewardBreakdown]] = field(default_factory=list)

    def worst(self, k: int = 3) -> list[tuple[str, RewardBreakdown]]:
        """점수가 낮은 표본 k개 — propose_fn 이 무엇을 고칠지 보는 용도."""
        return sorted(self.per_sample, key=lambda x: x[1].total)[:k]


@dataclass
class Round:
    """최적화 한 라운드의 기록."""

    index: int
    train: float
    val: float
    accepted: bool
    note: str = ""


@dataclass
class OptimizeResult:
    """최적화 종료 결과 — best_prompt 와 라운드 이력."""

    best_prompt: str
    best_val: float
    rounds: list[Round] = field(default_factory=list)
    stopped_early: bool = False


def evaluate(
    prompt: str,
    samples: list[Sample],
    extract_fn: ExtractFn,
    *,
    weights: RewardWeights | None = None,
    independent_fn: IndependentFn | None = None,
) -> EvalReport:
    """프롬프트를 표본 묶음에 대해 채점한다 (평균 reward + 표본별 분해).

    independent_fn 을 주면 각 추출 결과의 독립 신호(0~1)를 reward 에 섞는다
    (weights.independent 가 0보다 클 때만 총점에 반영 — 천장 뚫기).
    """
    per: list[tuple[str, RewardBreakdown]] = []
    for i, s in enumerate(samples):
        result = extract_fn(prompt, s.path)
        indep = independent_fn(result) if independent_fn is not None else None
        rep = reward(result, s.reference, weights=weights, independent=indep)
        per.append((s.name or f"sample[{i}]", rep))
    mean = sum(r.total for _, r in per) / len(per) if per else 0.0
    return EvalReport(prompt=prompt, mean=mean, per_sample=per)


def optimize_prompt(
    initial_prompt: str,
    train: list[Sample],
    val: list[Sample],
    *,
    extract_fn: ExtractFn,
    propose_fn: ProposeFn,
    weights: RewardWeights | None = None,
    independent_fn: IndependentFn | None = None,
    patience: int = 3,
    max_rounds: int = 50,
    min_delta: float = 1e-9,
    on_round: Callable[[Round], None] | None = None,
) -> OptimizeResult:
    """val 점수가 오를 때만 프롬프트를 채택하는 탐욕적 언덕오르기(과적합 가드 포함).

    매 라운드: best_prompt 에서 출발해 후보를 제안받고, *val* 로만 채택을 판정한다.
    train 만 오르고 val 이 안 오르면(외우기) 폐기하고 stale 카운트를 올린다.
    stale 가 patience 에 도달하면 early stopping.

    independent_fn 을 주면(+weights.independent>0) 독립 신호를 reward 에 섞어
    레퍼런스 천장을 넘는 방향으로 끌어당긴다(docs/rl-parsing.md §1).
    """
    def _eval(prompt, samples):
        return evaluate(
            prompt, samples, extract_fn, weights=weights, independent_fn=independent_fn
        ).mean

    best_prompt = initial_prompt
    best_val = _eval(best_prompt, val)
    best_train = _eval(best_prompt, train)

    rounds: list[Round] = []
    stale = 0
    stopped_early = False

    for i in range(max_rounds):
        feedback = evaluate(
            best_prompt, train, extract_fn, weights=weights, independent_fn=independent_fn
        )
        candidate = propose_fn(best_prompt, feedback)

        cand_train = _eval(candidate, train)
        cand_val = _eval(candidate, val)

        accepted = cand_val > best_val + min_delta
        note = ""
        if accepted:
            best_prompt, best_val, best_train = candidate, cand_val, cand_train
            stale = 0
        else:
            stale += 1
            if cand_train > best_train + min_delta and cand_val <= best_val:
                note = "overfit: train↑ & val↓ — 폐기"

        rnd = Round(index=i, train=cand_train, val=cand_val, accepted=accepted, note=note)
        rounds.append(rnd)
        if on_round is not None:
            on_round(rnd)

        if stale >= patience:
            stopped_early = True
            break

    return OptimizeResult(
        best_prompt=best_prompt,
        best_val=best_val,
        rounds=rounds,
        stopped_early=stopped_early,
    )


def final_test(
    prompt: str,
    test: list[Sample],
    extract_fn: ExtractFn,
    *,
    weights: RewardWeights | None = None,
) -> EvalReport:
    """test 셋으로 *딱 한 번* 일반화 점수를 확인한다 (최적화 중엔 호출 금지)."""
    return evaluate(prompt, test, extract_fn, weights=weights)
