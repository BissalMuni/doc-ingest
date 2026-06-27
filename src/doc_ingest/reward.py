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
    """축별 가중치. 합이 1이 되도록 권장(강제는 아님).

    independent 는 레퍼런스를 *흉내내는* 세 축(text/structure/table)과 달리
    레퍼런스와 독립인 신호(validator 통과율·다운스트림 성공)에 주는 가중치다.
    기본 0 → 끄면 순수 Path A(레퍼런스 흉내, 천장=레퍼런스 품질). 0보다 키우면
    레퍼런스 품질이라는 천장을 뚫는 쪽으로 끌어당긴다(docs/rl-parsing.md §1).
    """

    text: float = 0.5  # 블록 텍스트 F1
    structure: float = 0.3  # 읽기순서/블록종류 일치
    table: float = 0.2  # 표 셀 정확도
    independent: float = 0.0  # 천장 뚫기용 독립 신호 (기본 끔)


@dataclass
class RewardBreakdown:
    """축별 점수 + 총점. 디버깅·로깅용으로 분해해서 남긴다."""

    text_f1: float = 0.0
    structure: float = 0.0
    table: float = 0.0
    independent: float = 0.0
    total: float = 0.0
    detail: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "text_f1": self.text_f1,
            "structure": self.structure,
            "table": self.table,
            "independent": self.independent,
            "total": self.total,
            "detail": self.detail,
        }


def reward(
    result: ExtractResult,
    reference: ExtractResult,
    *,
    weights: RewardWeights | None = None,
    independent: float | None = None,
) -> RewardBreakdown:
    """result 가 reference(정답)에 얼마나 가까운지 0~1 로 채점한다.

    independent 는 레퍼런스와 무관한 외부 신호(0~1) — 예: validator 통과율
    (validator_pass_rate) 또는 다운스트림 성공률. weights.independent 가 0보다
    클 때만 총점에 섞인다. None 이면 0 으로 본다(축이 비활성이면 영향 없음).
    """
    w = weights or RewardWeights()
    text_f1 = _text_f1(result.blocks, reference.blocks)
    structure = _structure_score(result.blocks, reference.blocks)
    table = _table_accuracy(result.blocks, reference.blocks)
    indep = 0.0 if independent is None else independent
    total = (
        w.text * text_f1
        + w.structure * structure
        + w.table * table
        + w.independent * indep
    )
    return RewardBreakdown(
        text_f1=text_f1,
        structure=structure,
        table=table,
        independent=indep,
        total=total,
        detail={"weights": vars(w)},
    )


def validator_pass_rate(result: ExtractResult, validators) -> float:
    """validator 통과율(0~1) — 천장 뚫기용 독립 신호.

    각 validator.validate(result).ok 의 True 비율. reference 를 안 보고 *규칙*으로
    만 채점하므로 레퍼런스 품질 천장과 독립이다. validator 가 없으면 1.0.
    reward(independent=...) 에 그대로 넣어 쓴다.
    """
    validators = list(validators)
    if not validators:
        return 1.0
    return sum(1 for v in validators if v.validate(result).ok) / len(validators)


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


def _kind_in(kind: str, needles: tuple[str, ...]) -> bool:
    k = (kind or "").lower()
    return any(n in k for n in needles)


# --- 블록 정렬 (matching) --------------------------------------------------

def _block_tokens(b: Block) -> Counter:
    """블록 하나의 정규화 토큰 멀티셋."""
    return Counter(_normalize(b.text).split())


def _bbox_iou(a, b) -> float:
    """두 bbox(x0,y0,x1,y1) 의 IoU. 한쪽이라도 없으면 0."""
    if not a or not b:
        return 0.0
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    iw, ih = max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = max(0.0, ax1 - ax0) * max(0.0, ay1 - ay0)
    area_b = max(0.0, bx1 - bx0) * max(0.0, by1 - by0)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def _aligned_token_f1(pred: list[Block], gold: list[Block]) -> float:
    """블록을 정렬한 뒤 *짝지어진 블록 안에서만* 겹친 토큰으로 F1 을 낸다.

    문서 전체 토큰 가방(bag)과 달리, 같은 토큰이라도 *다른 블록*에 흩어져 있으면
    겹침으로 치지 않는다 → 블록 경계가 어긋난(읽기순서가 망가진) 추출에 패널티.
    정렬은 토큰 겹침이 큰 쌍부터 greedy, 동률이면 bbox IoU 로 가른다.
    짝 못 지은 블록의 토큰은 분모에만 남아 precision/recall 을 깎는다.
    """
    if not pred and not gold:
        return 1.0
    ptok = [_block_tokens(b) for b in pred]
    gtok = [_block_tokens(b) for b in gold]
    total_pred = sum(sum(c.values()) for c in ptok)
    total_gold = sum(sum(c.values()) for c in gtok)
    if total_pred == 0 and total_gold == 0:
        return 1.0

    candidates = []
    for i, pi in enumerate(ptok):
        for j, gj in enumerate(gtok):
            ov = sum((pi & gj).values())
            if ov > 0:
                candidates.append((ov, _bbox_iou(pred[i].bbox, gold[j].bbox), i, j))
    candidates.sort(key=lambda t: (t[0], t[1]), reverse=True)

    used_p: set[int] = set()
    used_g: set[int] = set()
    overlap = 0
    for ov, _iou, i, j in candidates:
        if i in used_p or j in used_g:
            continue
        used_p.add(i)
        used_g.add(j)
        overlap += ov

    if overlap == 0 or total_pred == 0 or total_gold == 0:
        return 0.0
    precision = overlap / total_pred
    recall = overlap / total_gold
    return 2 * precision * recall / (precision + recall)


# --- 축별 채점 -------------------------------------------------------------

def _text_f1(pred: list[Block], gold: list[Block]) -> float:
    """블록 정렬 기반 토큰 F1.

    블록을 bbox/토큰겹침으로 짝지은 뒤 짝 안에서 겹친 토큰으로 F1 을 낸다 —
    문서 전체 토큰 가방보다 읽기순서/블록경계 붕괴에 민감하다.
    """
    return _aligned_token_f1(pred, gold)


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
    """표 셀(블록) 정렬 기반 토큰 F1.

    표류 블록(table/cell/row)만 추려 _aligned_token_f1 으로 짝지어 채점한다 —
    셀 단위 정렬에 가까워, 전체 표 토큰을 한 가방에 쏟던 1차 구현보다 셀이
    뒤섞인 표에 민감하다. 양쪽 다 표가 없으면 1.0(감점 없음), 한쪽에만 있으면 0.
    (완전한 TEDS 는 셀 그리드 메타데이터가 필요 — Block 에 그리드가 생기면 교체.)
    """
    pred_t = [b for b in pred if _kind_in(b.kind, _TABLE_KINDS)]
    gold_t = [b for b in gold if _kind_in(b.kind, _TABLE_KINDS)]
    return _aligned_token_f1(pred_t, gold_t)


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
