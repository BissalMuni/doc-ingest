"""실제 Claude CLI 백엔드로 Path A 최적화 루프를 1라운드 돌려 end-to-end 검증.

샘플 픽스처(sample_articles)의 expected.json 을 정답으로 두고, 실 CLI 추출
(make_extract_fn, sonnet)/제안(make_propose_fn, opus)을 주입해 optimize_prompt 를
딱 1라운드 돌린다. 라운드별 train/val 점수와 채택 여부, 그리고 채택된 best
프롬프트로 추출한 블록을 출력한다.

    python scripts/run_loop_demo.py

주의: 실제 Max OAuth CLI 를 호출하므로 토큰을 소모하고 시간이 걸린다(수 분).
"""
from __future__ import annotations

import os
import time

from doc_ingest import (
    RewardWeights,
    Sample,
    load_result,
    optimize_prompt,
)
from doc_ingest.llm import extract_with_prompt, make_extract_fn, make_propose_fn

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CASE = os.path.join(ROOT, "tests", "fixtures", "pdf", "sample_articles")
PDF = os.path.join(CASE, "input.pdf")
EXPECTED = os.path.join(CASE, "expected.json")

# 일부러 약한 초기 프롬프트 — 루프가 propose 로 개선할 여지를 남긴다.
INITIAL = "블록을 그대로 두라."

# 표가 없는 문서이므로 표 축 가중치는 0, 텍스트/구조에 몰아준다.
WEIGHTS = RewardWeights(text=0.6, structure=0.4, table=0.0, independent=0.0)


def main() -> None:
    reference = load_result(EXPECTED)
    print(f"reference: {len(reference.blocks)} blocks (정답지)")

    sample = Sample(path=PDF, reference=reference, name="sample_articles")
    # 문서 한 개뿐이라 train=val 동일 — 여기선 *루프 기계*가 도는지 검증이 목적.
    train = [sample]
    val = [sample]

    extract_fn = make_extract_fn(model="sonnet")
    propose_fn = make_propose_fn(model="opus")

    def on_round(r) -> None:
        print(
            f"[round {r.index}] train={r.train:.3f} val={r.val:.3f} "
            f"accepted={r.accepted} {r.note}"
        )

    t0 = time.monotonic()
    res = optimize_prompt(
        INITIAL,
        train,
        val,
        extract_fn=extract_fn,
        propose_fn=propose_fn,
        weights=WEIGHTS,
        patience=1,
        max_rounds=1,
        on_round=on_round,
    )
    dt = time.monotonic() - t0

    print("\n=== 결과 ===")
    print(f"소요: {dt:.1f}s, 라운드 {len(res.rounds)}개, early_stop={res.stopped_early}")
    print(f"best_val={res.best_val:.3f}")
    print(f"best_prompt: {res.best_prompt[:200]!r}")

    print("\n=== best 프롬프트로 추출한 블록 ===")
    out = extract_with_prompt(PDF, res.best_prompt, model="sonnet")
    for i, b in enumerate(out.blocks):
        print(f"  [{i}] {b.kind}: {b.text[:70]!r}")


if __name__ == "__main__":
    main()
