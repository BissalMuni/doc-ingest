"""정답지를 train / validation / test 로 결정적으로 나눈다.

과적합 방지의 첫 단추는 *데이터 분리*다(docs/rl-parsing.md §2). 라이브러리는
분리만 책임지고, 어떤 문서가 train 인지 등 도메인 판단은 호출자가 stratify 로 준다.

- **결정적**: 같은 (samples, seed) 면 항상 같은 split. seed 만 바꿔 재현 가능한 재분할.
- **stratify**: 종류별(스캔본/텍스트본, 기관 양식 등) 비율을 보존해 한 종류 과적합을
  줄인다. 키 함수를 주면 각 그룹을 같은 비율로 쪼개 합친다.
- **test 는 끝까지 안 본다**: 분리만 해두고 final_test() 에서 딱 한 번 쓴다.
"""
from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from doc_ingest.optimize import Sample


@dataclass
class Split:
    """train / validation / test 세 묶음."""

    train: list[Sample]
    val: list[Sample]
    test: list[Sample]

    def __iter__(self):
        return iter((self.train, self.val, self.test))

    @property
    def sizes(self) -> tuple[int, int, int]:
        return (len(self.train), len(self.val), len(self.test))


def _counts(n: int, ratios: tuple[float, float, float]) -> tuple[int, int, int]:
    """n 개를 ratios 로 나눈 정수 개수 (최대잔여법으로 합=n 보존)."""
    total = sum(ratios)
    raw = [n * r / total for r in ratios]
    base = [int(x) for x in raw]
    rem = n - sum(base)
    # 소수부가 큰 순서로 남는 자리를 배분 (동률이면 앞 버킷 우선)
    order = sorted(range(3), key=lambda i: (raw[i] - base[i], -i), reverse=True)
    for i in order[:rem]:
        base[i] += 1
    return base[0], base[1], base[2]


def train_val_test_split(
    samples: list[Sample],
    *,
    ratios: tuple[float, float, float] = (0.7, 0.15, 0.15),
    seed: int = 0,
    stratify: Callable[[Sample], str] | None = None,
) -> Split:
    """samples 를 train/val/test 로 결정적으로 나눈다.

    ratios 합이 1일 필요는 없다(내부에서 정규화). stratify 가 주어지면 그룹별로
    같은 비율을 적용해 종류 분포를 보존한다. 작은 그룹은 최대잔여법으로 배분되어
    한 개짜리 그룹도 train 부터 채워진다.
    """
    if any(r < 0 for r in ratios) or sum(ratios) <= 0:
        raise ValueError(f"ratios 는 음수가 아니고 합이 0보다 커야 한다: {ratios}")

    groups: dict[str, list[Sample]] = defaultdict(list)
    if stratify is None:
        groups[""] = list(samples)
    else:
        for s in samples:
            groups[stratify(s)].append(s)

    train: list[Sample] = []
    val: list[Sample] = []
    test: list[Sample] = []
    for key in sorted(groups):  # 키 정렬 → 결정성
        items = list(groups[key])
        random.Random(f"{seed}:{key}").shuffle(items)
        n_tr, n_va, _ = _counts(len(items), ratios)
        train += items[:n_tr]
        val += items[n_tr : n_tr + n_va]
        test += items[n_tr + n_va :]

    return Split(train=train, val=val, test=test)
