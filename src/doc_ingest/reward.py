"""파싱 결과를 정답(레퍼런스)에 견줘 0~1 점수로 채점한다.

validator 가 통과/실패(불리언)를 낸다면, reward 는 연속 점수를 낸다.
Path A 최적화 루프가 이 점수의 train/val 평균으로 프롬프트를 채택/폐기한다.

⚠️ 단일 점수 금지(굿하트 방지): 텍스트·구조·표 여러 축을 가중합한다.
설계 배경은 docs/rl-parsing.md 참고.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from doc_ingest.models import Block, ExtractResult

# 표로 간주하는 블록 kind 의 부분 문자열 (opendataloader 의 table 류 노드 등)
_TABLE_KINDS = ("table", "cell", "row")


@dataclass
class RewardWeights:
    """축별 가중치. 합이 1이 되도록 권장(강제는 아님)."""

    text: float = 0.5  # 블록 텍스트 F1
    structure: float = 0.3  # 읽기순서/블록종류 일치
    table: float = 0.2  # 표 셀 정확도


@dataclass
class RewardBreakdown:
    """축별 점수 + 총점. 디버깅·로깅용으로 분해해서 남긴다."""

    text_f1: float = 0.0
    structure: float = 0.0
    table: float = 0.0
    total: float = 0.0
    detail: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "text_f1": self.text_f1,
            "structure": self.structure,
            "table": self.table,
            "total": self.total,
            "detail": self.detail,
        }


def reward(
    result: ExtractResult,
    reference: ExtractResult,
    *,
    weights: RewardWeights | None = None,
) -> RewardBreakdown:
    """result 가 reference(정답)에 얼마나 가까운지 0~1 로 채점한다."""
    w = weights or RewardWeights()
    text_f1 = _text_f1(result.blocks, reference.blocks)
    structure = _structure_score(result.blocks, reference.blocks)
    table = _table_accuracy(result.blocks, reference.blocks)
    total = w.text * text_f1 + w.structure * structure + w.table * table
    return RewardBreakdown(
        text_f1=text_f1,
        structure=structure,
        table=table,
        total=total,
        detail={"weights": vars(w)},
    )


def mean_reward(pairs: list[tuple[ExtractResult, ExtractResult]]) -> float:
    """(result, reference) 쌍 묶음의 평균 총점. train/val 평가 단위.

    과적합 방지: 한 문서 점수가 아니라 여러 문서 평균으로 프롬프트를 평가한다.
    """
    if not pairs:
        return 0.0
    return sum(reward(r, ref).total for r, ref in pairs) / len(pairs)


# --- 정규화 / 토큰화 -------------------------------------------------------

def _normalize(text: str) -> str:
    """공백·전각/반각·개행·하이픈 차이를 흡수해 비교를 안정화한다.

    폰트 글리프 깨짐(파서 문제 아님)까지는 못 살리지만, 표기 흔들림은 줄인다.
    """
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("­", "")  # soft hyphen
    text = re.sub(r"\s+", " ", text)
    return text.strip().casefold()


def _tokens(blocks: list[Block], *, kinds: tuple[str, ...] | None = None) -> Counter:
    """블록들의 텍스트를 정규화해 토큰 멀티셋(Counter)으로 만든다.

    kinds 가 주어지면 해당 종류의 블록만 센다(예: 표만).
    """
    counter: Counter = Counter()
    for b in blocks:
        if kinds is not None and not _kind_in(b.kind, kinds):
            continue
        counter.update(_normalize(b.text).split())
    return counter


def _kind_in(kind: str, needles: tuple[str, ...]) -> bool:
    k = (kind or "").lower()
    return any(n in k for n in needles)


def _multiset_f1(pred: Counter, gold: Counter) -> float:
    """토큰 멀티셋 F1. 양쪽 다 비면 1.0(비교 대상 없음 = 일치로 본다)."""
    if not pred and not gold:
        return 1.0
    overlap = sum((pred & gold).values())
    if overlap == 0:
        return 0.0
    precision = overlap / sum(pred.values())
    recall = overlap / sum(gold.values())
    return 2 * precision * recall / (precision + recall)


# --- 축별 채점 -------------------------------------------------------------

def _text_f1(pred: list[Block], gold: list[Block]) -> float:
    """블록 텍스트의 토큰 F1 (문서 단위 멀티셋).

    블록 단위 정렬(matching) 없이 문서 전체 토큰 가방으로 먼저 잡는다 — 신호가
    가장 또렷한 1차 구현. 추후 bbox/순서 기반 블록 정렬로 정밀화 가능.
    """
    return _multiset_f1(_tokens(pred), _tokens(gold))


def _structure_score(pred: list[Block], gold: list[Block]) -> float:
    """블록 종류(kind) 시퀀스의 읽기순서 일치도 (LCS 기반).

    순서를 보존하며 같은 종류가 같은 자리에 오는지를 본다.
    """
    a = [(_b_kind(b)) for b in pred]
    b = [(_b_kind(x)) for x in gold]
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    lcs = _lcs_len(a, b)
    return lcs / max(len(a), len(b))


def _table_accuracy(pred: list[Block], gold: list[Block]) -> float:
    """표 텍스트 토큰 F1 (셀 정확도의 1차 근사).

    양쪽 모두 표가 없으면 1.0(감점 없음). 한쪽에만 있으면 멀티셋 F1 이 자연히
    0 쪽으로 떨어진다. 추후 셀 그리드 정렬 + TEDS 류로 정밀화 가능.
    """
    pred_t = _tokens(pred, kinds=_TABLE_KINDS)
    gold_t = _tokens(gold, kinds=_TABLE_KINDS)
    return _multiset_f1(pred_t, gold_t)


def _b_kind(b: Block) -> str:
    return (b.kind or "").lower()


def _lcs_len(a: list, b: list) -> int:
    """최장 공통 부분수열 길이 (DP)."""
    m, n = len(a), len(b)
    dp = [0] * (n + 1)
    for i in range(1, m + 1):
        prev = 0
        ai = a[i - 1]
        for j in range(1, n + 1):
            tmp = dp[j]
            dp[j] = prev + 1 if ai == b[j - 1] else max(dp[j], dp[j - 1])
            prev = tmp
    return dp[n]
