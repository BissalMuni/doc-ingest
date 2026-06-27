# 파싱 프롬프트를 점수로 최적화하기 (RL/탐색) — 설계 초안

> doc-ingest 의 PDF 파싱 품질을, **이미 잘 파싱된 결과를 정답(라벨)으로 놓고**
> 점수 기반으로 끌어올리는 방법. 이 문서는 ① 과적합 방지 체크리스트, ② Path A
> 레시피, ③ 보상 함수 스켈레톤 세 가지를 담는다.

---

## 0. 한 줄 요약

정답지가 생겨 **채점은 지도학습처럼 또렷**해졌다. 하지만 *프롬프트를 고치는 일*은
"정답 프롬프트"가 없으므로 여전히 **점수 기반 탐색(RL 계열)**이다.

> **정답은 *출력*에 있지 *프롬프트*에 있지 않다.**

그리고 가장 중요한 함정 하나 — **"내 파싱을 정답으로" 두면, *내 현재 최선*이 천장**이다.

---

## 1. 먼저 정할 것 — 목적 (Path A냐 천장 뚫기냐)

"이미 잘 된 파싱 = 정답"으로 놓는 순간, 최적화는 그 정답을 *흉내*낸다.
따라서 **현재 레퍼런스 품질을 넘을 수 없다**(천장 = 레퍼런스 품질). 레퍼런스에
오류가 있으면 그 오류까지 배운다.

| 목적 | 방법 | 천장 |
|------|------|------|
| 싼 경로(LLM 프롬프트)를 **내 현재 최선만큼** 끌어올려 새 문서에 **대량 적용** | **Path A** (이 문서) | 레퍼런스 품질 = OK, 의도된 것 |
| 파싱을 **지금보다 더** 잘하게 | "내 파스 흉내"로는 불가. **독립 품질 신호** 필요 | 천장을 뚫음 |

> 알파고 비유: 알파고는 "사람 수를 흉내내라"가 아니라 **"이겨라"(독립된 결과)**로
> 보상받아 사람을 넘었다. "내 파스를 맞춰라"는 흉내(지도)라 나를 못 넘는다.

**천장을 뚫는 독립 신호**(Path A 보상에 가중치로 섞을 수도 있음):
- 규칙 검증 통과 여부 (`doc_ingest.validators` — 예: 조문 번호 연속성)
- 사람이 확인한 "어려운 케이스" 정답
- **다운스트림 성공** — 예: law-matcher 가 이 파스로 올바르게 매칭했는가

### 갈림길 정리

- **Path A (가벼움·추천)**: 외부엔진 + LLM 프롬프트 유지 → *프롬프트를 점수로 최적화*.
  가중치 학습 0. → 이 문서가 다루는 범위.
- **Path B (무거움·진짜 지도학습)**: (PDF/텍스트 → 좋은 파스) 쌍으로 *추출 모델을
  파인튜닝*. 모델이 내재화. 라벨이 아주 많이 필요. → 지금은 보류.

---

## 2. 과적합 방지 설계 체크리스트

> 핵심 원리: **train 을 잘하는 게 목표가 아니라, train 과 validation 의 *간극*을
> 보는 게 목표다.**
>
> ```
> train 점수 ↑  &  validation 점수 ↑   → 진짜 좋아지는 중 ✅
> train 점수 ↑  &  validation 점수 ↓   → 외우기 시작 (과적합) ⚠️ 멈춰
> ```

### 데이터 — "한 문서 외우기" 막기
- [ ] **train / validation / test 분리.** test 는 *끝까지 안 본다*. 마지막에 딱 한 번.
- [ ] **문서 다양성 확보.** 같은 종류(같은 기관 양식)만 잔뜩이면 그 양식에 과적합.
      스캔본/텍스트본, 표 많은 것/적은 것, 단/다단, 깨끗한 것/지저분한 것을 *섞는다*.
- [ ] **배치로 평균.** 프롬프트를 *한 문서* 점수가 아니라 *여러 문서 평균* 점수로 평가.
      (미니배치 — 한 표에 안 휘둘리기)

### 목표(보상) — 굿하트 막기
- [ ] **단일 점수 금지.** "유사도 하나"만 올리면 그 지표만 해킹된다.
      *구조 + 텍스트 + 표* 여러 축을 가중합한다.
- [ ] **지표를 *움직이는 과녁*으로.** 고정 검증셋만 보면 거기 과적합 →
      주기적으로 새 문서를 검증셋에 투입.

### 프롬프트 — "여백" 남기기
- [ ] **과하게 길고 구체적인 프롬프트 경계.** 특정 문서 사례를 프롬프트에 박아넣으면
      (예: "○○기관 양식은 이렇게") 그게 과적합. 일반 규칙으로 추상화.
- [ ] **100%를 노리지 않기.** train 점수 100%면 오히려 의심. (堅强則折 — 굳으면
      부러진다) validation 이 같이 안 오르면 멈춘다.

### 운영 — 축적 루프
- [ ] **miss_log → 정답지 성장.** 실패 케이스를 계속 픽스처로 박제. 정답지가 *커지고
      다양해질수록* 과적합 여지가 준다. (doc-ingest 원래 철학 그대로)
- [ ] **early stopping.** validation 점수가 *떨어지기 시작하면* 거기서 멈춘다.
      그 지점이 일반화 정점.

---

## 3. Path A 레시피

1. **정답지 분리** — train / validation / test.
   - 박제 위치: `tests/fixtures/pdf/<case>/` (input.pdf + expected.json)
2. **거리(보상) 정의가 진짜 일이다.** "가장 가깝게"를 구체화:
   *블록 텍스트 F1 + 구조 점수 + 표 셀 정확도*의 가중합. (→ 4절 스켈레톤)
   이게 없으면 시작도 못 한다.
3. **루프**:
   ```
   현재 프롬프트
     → train 평균 점수 측정
     → (LLM 이 프롬프트 수정 제안)
     → validation 점수가 오르면 채택, 아니면 폐기
     → early stopping 조건까지 반복
   ```
4. **test(한 번도 안 본 것)로 일반화 확인** — 한 문서 외우기 방지. 끝에 딱 한 번.
5. **떨어진 케이스 → `miss_log` → 정답지에 추가** (doc-ingest 축적 루프 그대로).

### 데이터 흐름 (기존 파이프라인과의 접점)

```
profiler → registry → strategy.extract → ExtractResult
                                              │
                              reward(result, reference)  ← expected.json
                                              │
                                  train/val 평균 → 프롬프트 채택/폐기
                                              │
                              실패 → miss_log → 정답지 성장
```

보상 계산은 `validators/` 와 형제 관계다: validator 는 **불리언/이슈**(통과·실패)를
내고, reward 는 **연속 점수**(0~1)를 낸다. 둘 다 `ExtractResult` 를 입력으로 받는다.

---

## 4. 보상 함수 스켈레톤

> ⚠️ **스켈레톤이다.** 시그니처와 골격만 잡았고, 정렬(matching)·정규화·표 셀 비교의
> 실제 알고리즘은 TODO 로 남겼다. "거리 정의가 진짜 일"이라는 말 그대로, 여기 채우는
> 게 핵심 작업이다.

제안 위치: `src/doc_ingest/reward.py`

```python
"""파싱 결과를 정답(레퍼런스)에 견줘 0~1 점수로 채점한다.

validator 가 통과/실패(불리언)를 낸다면, reward 는 연속 점수를 낸다.
Path A 최적화 루프가 이 점수의 train/val 평균으로 프롬프트를 채택/폐기한다.

⚠️ 단일 점수 금지(굿하트 방지): 텍스트·구조·표 여러 축을 가중합한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from doc_ingest.models import Block, ExtractResult


@dataclass
class RewardWeights:
    """축별 가중치. 합이 1이 되도록 권장(강제는 아님)."""

    text: float = 0.5      # 블록 텍스트 F1
    structure: float = 0.3 # 읽기순서/블록종류 일치
    table: float = 0.2     # 표 셀 정확도


@dataclass
class RewardBreakdown:
    """축별 점수 + 총점. 디버깅·로깅용으로 분해해서 남긴다."""

    text_f1: float = 0.0
    structure: float = 0.0
    table: float = 0.0
    total: float = 0.0
    detail: dict = field(default_factory=dict)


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
        detail={"weights": w.__dict__},
    )


# --- 축별 채점 (TODO: 실제 알고리즘) -------------------------------------

def _text_f1(pred: list[Block], gold: list[Block]) -> float:
    """블록 텍스트의 토큰/문자 F1.

    TODO:
      - pred 블록 ↔ gold 블록 정렬(matching): bbox/순서 기반 또는 텍스트 유사도 기반
      - 정규화: 공백·개행·하이픈·전각/반각 통일 (폰트 글리프 깨짐 주의)
      - precision/recall → F1
    """
    raise NotImplementedError


def _structure_score(pred: list[Block], gold: list[Block]) -> float:
    """읽기순서 + 블록 종류(kind) 일치도.

    TODO:
      - kind(paragraph/table/heading/list 등) 일치율
      - 읽기순서 보존: 정렬된 시퀀스의 순서 일치(예: Kendall tau / LCS)
    """
    raise NotImplementedError


def _table_accuracy(pred: list[Block], gold: list[Block]) -> float:
    """표 셀 정확도. 표 블록이 없으면 1.0(감점 없음) 또는 제외 처리.

    TODO:
      - 표 블록 식별(kind == "table" 등)
      - 셀 그리드 정렬 후 셀 단위 정확도 (TEDS 등 참고)
      - 표가 한쪽에만 있으면 패널티 정책 결정
    """
    raise NotImplementedError


# --- 배치 평균 (과적합 방지: 한 문서에 안 휘둘리기) -----------------------

def mean_reward(pairs: list[tuple[ExtractResult, ExtractResult]]) -> float:
    """(result, reference) 쌍 묶음의 평균 총점. train/val 평가 단위."""
    if not pairs:
        return 0.0
    return sum(reward(r, ref).total for r, ref in pairs) / len(pairs)
```

### 채울 때 결정해야 할 것 (열린 질문)
- **블록 정렬(matching)** 을 무엇 기준으로? bbox 겹침 / 순서 / 텍스트 유사도 / 헝가리안.
- **표 점수**: TEDS 같은 트리 편집거리까지 갈지, 셀 단위 정확도로 충분할지.
- **정규화 범위**: 폰트 글리프 깨짐(파서 문제 아님)을 어디까지 관대하게 볼지.
- **독립 신호 혼합**: 천장을 뚫으려면 validator 통과율·다운스트림 성공을 가중치로 섞을지.

---

## 5. 최적화 루프 드라이버 (`optimize.py`)

루프와 과적합 가드만 라이브러리가 책임지고, *추출*과 *프롬프트 수정*은 주입한다.

```python
from doc_ingest import Sample, optimize_prompt, final_test

train = [Sample(path, reference=gold) for ...]   # 정답지 분리
val   = [...]
test  = [...]  # 끝까지 안 본다

def extract_fn(prompt, path):     # 당신의 LLM/엔진 호출
    ...                           # -> ExtractResult

def propose_fn(prompt, feedback): # LLM 이 feedback.worst() 보고 프롬프트 수정안
    ...                           # -> 새 prompt 문자열

res = optimize_prompt(
    initial_prompt, train, val,
    extract_fn=extract_fn, propose_fn=propose_fn,
    patience=3,                   # val 3라운드 정체 시 early stop
)
print(res.best_prompt, res.best_val)
final = final_test(res.best_prompt, test, extract_fn)   # 딱 한 번
```

가드: **val 이 오를 때만 채택**, train↑·val↓ 면 `overfit` 노트 후 폐기,
patience 라운드 정체 시 `stopped_early`. test 는 `final_test` 에서만 본다.

## 6. 다음 단계

- [x] `tests/fixtures/pdf/<case>/` 픽스처 골격 + 로더(`serialize.load_result`, `conftest.load_case`)
- [x] `reward.py` 의 `_text_f1`/`_structure`/`_table` 1차 구현 (문서 단위 토큰)
- [x] 프롬프트 최적화 루프 드라이버 (`optimize.py` — val 채택/폐기 → early stopping)
- [x] train/val/test 실제 스플릿 헬퍼 (`split.train_val_test_split` — 결정적 seed + stratify)
- [x] `_text_f1` 블록 정렬(토큰 겹침 greedy + bbox IoU tie-break) 정밀화, 표 축 셀(블록) 정렬로 교체
      (완전한 TEDS 는 셀 그리드 메타데이터가 생기면 교체 — Block 에 그리드 없음)
- [x] 천장 뚫기용 독립 신호 보상 혼합 (`RewardWeights.independent` + `reward(independent=)`,
      `validator_pass_rate`, `optimize` 의 `independent_fn` 훅)
- [x] `extract_fn`/`propose_fn` 실구현 — **Claude Code CLI(`claude -p`, Max 구독 OAuth)** 로
      구현. `doc_ingest.llm`: `ClaudeCLI` 러너 + `make_extract_fn`/`make_propose_fn` 팩토리 +
      production 등록용 `LLMPostProcessStrategy`. API 키·과금 없음(`--bare` 금지: OAuth 안 읽음).

### 실제 루프 돌리는 법 (Claude CLI 백엔드)

```python
from doc_ingest import optimize_prompt, final_test, train_val_test_split
from doc_ingest.llm import make_extract_fn, make_propose_fn

tr, va, te = train_val_test_split(samples, seed=0)   # 정답지 분리
res = optimize_prompt(
    initial_prompt, tr, va,
    extract_fn=make_extract_fn(model="sonnet"),      # 1차 추출 → claude 후처리
    propose_fn=make_propose_fn(model="opus"),        # worst 사례 보고 프롬프트 개선
    patience=3,
)
print(res.best_prompt, res.best_val)
final = final_test(res.best_prompt, te, make_extract_fn(model="sonnet"))  # 딱 한 번
```

남은 후속(선택): 표 축 완전 TEDS(셀 그리드 메타 필요), 실제 다문서 정답지 수집·박제.
