"""doc-ingest — 문서(PDF 우선)에서 구조화 데이터를 뽑는 재사용 라이브러리.

여러 프로젝트가 공유한다. 도메인 규칙(예: 법령 조문 검증)은 라이브러리가
모르고, 각 프로젝트가 Validator 를 구현해 extract(validators=[...]) 로 주입한다.
"""
from doc_ingest.extract import extract
from doc_ingest.models import Block, DocProfile, ExtractResult, PageProfile, Route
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
]
__version__ = "0.1.0"
