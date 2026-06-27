"""train/val/test 스플릿 헬퍼 테스트."""
import copy

from doc_ingest import Sample, train_val_test_split
from doc_ingest.models import Block, ExtractResult, Route


def _gold():
    return ExtractResult(
        path="x", strategy="s", route=Route.TEXT_LAYER,
        blocks=[Block(kind="paragraph", text="a", page_no=1)],
    )


def _samples(n):
    return [Sample(path=f"{i}.pdf", reference=_gold(), name=f"s{i}") for i in range(n)]


def test_split_preserves_count_and_partitions():
    s = train_val_test_split(_samples(10))
    assert s.sizes == (7, 2, 1)  # 0.7/0.15/0.15 → 최대잔여법
    names = [x.name for x in s.train + s.val + s.test]
    assert sorted(names) == sorted(f"s{i}" for i in range(10))  # 빠짐/중복 없음


def test_split_is_deterministic():
    a = train_val_test_split(_samples(20), seed=7)
    b = train_val_test_split(_samples(20), seed=7)
    assert [x.name for x in a.train] == [x.name for x in b.train]
    assert [x.name for x in a.test] == [x.name for x in b.test]


def test_split_seed_changes_partition():
    a = train_val_test_split(_samples(20), seed=1)
    b = train_val_test_split(_samples(20), seed=2)
    assert [x.name for x in a.train] != [x.name for x in b.train]


def test_split_no_leakage_between_buckets():
    s = train_val_test_split(_samples(30), seed=3)
    tr = {x.name for x in s.train}
    va = {x.name for x in s.val}
    te = {x.name for x in s.test}
    assert tr.isdisjoint(va) and tr.isdisjoint(te) and va.isdisjoint(te)


def test_split_stratify_preserves_group_ratio():
    # route 종류별로 같은 비율을 유지하는지: 텍스트 10 + 스캔 10
    text = [Sample(path=f"t{i}.pdf", reference=_gold(), name=f"t{i}") for i in range(10)]
    scan_ref = copy.deepcopy(_gold())
    scan_ref.route = Route.SCANNED
    scan = [Sample(path=f"c{i}.pdf", reference=scan_ref, name=f"c{i}") for i in range(10)]

    s = train_val_test_split(
        text + scan, stratify=lambda x: x.reference.route.value, seed=0
    )
    # 각 그룹(10개)이 7/2/1 로 쪼개져 train 14, val 4, test 2
    assert s.sizes == (14, 4, 2)
    assert sum(1 for x in s.train if x.name.startswith("t")) == 7
    assert sum(1 for x in s.train if x.name.startswith("c")) == 7


def test_split_handles_empty():
    s = train_val_test_split([])
    assert s.sizes == (0, 0, 0)
