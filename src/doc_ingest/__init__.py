"""doc-ingest — 문서(PDF 우선)에서 구조화 데이터를 뽑는 재사용 라이브러리.

여러 프로젝트가 공유한다. 도메인 규칙(예: 법령 조문 검증)은 라이브러리가
모르고, 각 프로젝트가 Validator 를 구현해 extract(validators=[...]) 로 주입한다.
"""
from doc_ingest.extract import extract
from doc_ingest.models import Block, DocProfile, ExtractResult, PageProfile, Route
from doc_ingest.optimize import (
    EvalReport,
    OptimizeResult,
    Round,
    Sample,
    evaluate,
    final_test,
    optimize_prompt,
)
from doc_ingest.reward import (
    RewardBreakdown,
    RewardWeights,
    mean_reward,
    reward,
    validator_pass_rate,
)
from doc_ingest.serialize import dump_result, load_result, result_from_dict, result_to_dict
from doc_ingest.split import Split, train_val_test_split
from doc_ingest.validators.base import ValidationReport, Validator

__all__ = [
    "extract",
    "Block",
    "DocProfile",
    "ExtractResult",
    "PageProfile",
    "Route",
    "ValidationReport",
    "Validator",
    # 보상(채점) — Path A 프롬프트 최적화용
    "reward",
    "mean_reward",
    "RewardWeights",
    "RewardBreakdown",
    "validator_pass_rate",
    # 정답지 분리 — train/val/test
    "train_val_test_split",
    "Split",
    # 직렬화 — expected.json 박제/로드
    "result_to_dict",
    "result_from_dict",
    "dump_result",
    "load_result",
    # Path A 프롬프트 최적화 루프
    "optimize_prompt",
    "evaluate",
    "final_test",
    "Sample",
    "EvalReport",
    "OptimizeResult",
    "Round",
]
__version__ = "0.1.0"
