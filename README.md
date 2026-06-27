# doc-ingest

문서(PDF 우선)에서 **구조화 데이터를 뽑는 재사용 라이브러리**. 여러 프로젝트가 공유한다.
"파싱 노하우를 일회성으로 버리지 않고 축적해 효율을 극대화"하는 것이 목표다.

## 설계 요약

파싱 방법은 "텍스트레이어 vs OCR vs 비전LLM" 세 갈래가 아니라 **2축**이다:

- **글자 출처**: 텍스트 레이어 추출 vs OCR
- **구조 이해**: 단순 추출 vs 레이아웃 파서 vs 비전 LLM

[opendataloader](https://github.com/opendataloader-project/opendataloader-pdf)(한컴, Apache 2.0,
로컬 CPU)는 앞의 둘을 흡수한 **레이아웃 파서**라서 1순위 엔진으로 둔다.

```text
profiler  →  registry(전략 선택)  →  strategy.extract  →  validator(채점)  →  miss_log(실패 적재)
```

| 레이어 | 역할 |
|--------|------|
| `formats/pdf/profiler.py` | 페이지별 텍스트 커버리지 측정 → 라우팅(text_layer / scanned) |
| `registry.py` | priority 오름차순으로 첫 번째 가능한 전략 선택 |
| `strategies/opendataloader.py` | **1순위** — 텍스트+OCR+구조 JSON (priority 10) |
| `strategies/text_layer.py` | 폴백 — PyMuPDF 문단 추출 (priority 20) |
| `validators/base.py` | 검증 인터페이스 (도메인 규칙은 각 프로젝트가 주입) |
| `miss_log.py` | 검증 실패 케이스 적재 → 픽스처 후보 |

## 설치

```bash
# 기본 (PyMuPDF만)
pip install git+https://github.com/BissalMuni/doc-ingest.git

# opendataloader 1순위 엔진까지
pip install "doc-ingest[opendataloader] @ git+https://github.com/BissalMuni/doc-ingest.git"
```

로컬 개발(에디터블):

```bash
pip install -e "d:/Coding/doc-ingest[opendataloader,dev]"
```

## 사용

```python
from doc_ingest import extract

result = extract("some.pdf")
print(result.strategy)       # "opendataloader" 또는 "text_layer"
print(len(result.blocks))    # 추출된 블록 수
print(result.text)           # 전체 텍스트
```

### 도메인 검증기 주입 (예: 법령 조문)

라이브러리는 법령을 모른다. 각 프로젝트가 `Validator` 를 구현해 넘긴다:

```python
import re
from doc_ingest import extract, Validator, ValidationReport

class ArticleSequenceValidator:
    """제1조·제2조… 가 연속인지 검사 (law-matcher 도메인 규칙)."""
    name = "article_sequence"

    def validate(self, result) -> ValidationReport:
        nums = [int(m.group(1)) for b in result.blocks
                for m in re.finditer(r"제(\d+)조", b.text)]
        issues = []
        for prev, cur in zip(nums, nums[1:]):
            if cur not in (prev, prev + 1):
                issues.append(f"조문 번호 불연속: 제{prev}조 → 제{cur}조")
        return ValidationReport(ok=not issues, issues=issues)

result = extract("ordinance.pdf", validators=[ArticleSequenceValidator()])
# 검증 실패 시 .doc_ingest_misses.jsonl 에 자동 적재된다
```

## 축적 루프

1. 추출 → validator 자동 채점
2. 실패 → `miss_log` 에 적재 (`DOC_INGEST_MISS_LOG` 로 경로 지정)
3. 적재된 케이스를 `tests/fixtures/pdf/<case>/` 로 박제 (input.pdf + expected.json)
4. 회귀 테스트가 영구히 보호 → 일회성으로 버려지지 않음

## Path A 프롬프트 최적화 (Claude CLI 백엔드)

외부엔진 1차 추출 위에 LLM 후처리 프롬프트를 얹고, *이미 잘 된 파싱을 정답*으로
점수(reward)를 매겨 프롬프트를 끌어올린다. LLM 은 **Claude Code CLI(`claude -p`)**
로 호출하므로 Anthropic API 키·과금 없이 **Max 구독 OAuth** 를 그대로 쓴다.

```python
from doc_ingest import optimize_prompt, final_test, train_val_test_split
from doc_ingest.llm import make_extract_fn, make_propose_fn

tr, va, te = train_val_test_split(samples, seed=0)
res = optimize_prompt(
    initial_prompt, tr, va,
    extract_fn=make_extract_fn(model="sonnet"),   # 1차 추출 → claude 후처리
    propose_fn=make_propose_fn(model="opus"),     # worst 사례 보고 프롬프트 개선
    patience=3,
)
final = final_test(res.best_prompt, te, make_extract_fn(model="sonnet"))  # 끝에 딱 한 번
```

설계 배경·과적합 가드는 [`docs/rl-parsing.md`](docs/rl-parsing.md) 참고.

## 주의

- opendataloader 추출 품질은 PDF 의 임베드 폰트/인코딩에 의존한다. 폰트에 글리프가
  없으면 글자가 깨질 수 있다(파서 문제 아님).
- 스캔본 OCR 은 `OpenDataLoaderStrategy(hybrid_ocr=True)` 로 켠다(느림).

## 개발

```bash
pip install -e ".[opendataloader,dev]"
pytest
ruff check .
```
