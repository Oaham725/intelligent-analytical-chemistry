"""练习 4：谱库检索（余弦相似度）与阈值判断。

用纯组分模板（乙醇、甲醇、丙酮、水）对 6 个未知样品做检索；
输出 top-1/top-2、相似度、margin 与是否超过 0.95 阈值。

输出：results/library_search.csv

运行：
    python code/ch09_exercises/04_library_search.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
sys.path.insert(0, str(CODE / "ch09_data"))
import ch09_core as core  # noqa: E402
import make_dataset as synth  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RESULTS = CODE / "results"


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    ids, axis, X_unknown = core.load_spectra("unknowns.csv")
    with (core.DATA_DIR / "unknowns_key.csv").open(encoding="utf-8", newline="") as fh:
        key = {row["unknown_id"]: row for row in csv.DictReader(fh)}

    # 纯组分模板：与未知谱同一前向模型、同一预处理
    species = ["ethanol", "methanol", "acetone", "water"]
    concs = [40.0, 40.0, 40.0, 0.0]
    templates = []
    for sp, c in zip(species, concs):
        templates.append(synth.make_raman(c, sp, fluo=0.0, cosmic=0, noise=0.0005,
                                          seed=4242, fwhm=8.0, intensity=1.0))
    templates = np.asarray(templates)

    def prep(M: np.ndarray) -> np.ndarray:
        return core.preprocess(M, axis=axis, baseline=True, sg_window=0, normalise="snv")

    Xp = prep(X_unknown)
    Tp = prep(templates)

    rows = []
    print("=== 谱库检索（余弦相似度）===")
    print(f"{'unknown':8s} {'top-1':10s} {'score':>6s} {'top-2':10s} {'score':>6s} {'margin':>7s}  {'true':10s}")
    for sid, x in zip(ids, Xp):
        scores = [cosine(x, t) for t in Tp]
        order = np.argsort(scores)[::-1]
        top1, top2 = int(order[0]), int(order[1])
        true_sp = key[sid]["true_species"]
        margin = scores[top1] - scores[top2]
        rows.append({
            "unknown_id": sid,
            "top1": species[top1], "score1": f"{scores[top1]:.4f}",
            "top2": species[top2], "score2": f"{scores[top2]:.4f}",
            "margin": f"{margin:.4f}",
            "pass_0.95": int(scores[top1] >= 0.95),
            "true_species": true_sp,
            "correct": int(species[top1] == true_sp),
        })
        print(f"{sid:8s} {species[top1]:10s} {scores[top1]:6.3f} {species[top2]:10s} "
              f"{scores[top2]:6.3f} {margin:7.3f}  {true_sp:10s}")

    with (RESULTS / "library_search.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    n_correct = sum(r["correct"] for r in rows)
    print(f"\ntop-1 正确：{n_correct}/{len(rows)}；阈值 ≥ 0.95：{sum(r['pass_0.95'] for r in rows)}/{len(rows)}")
    print("注意：阈值 0.95 只是本示例的约定，实际应由已知阳性/阴性样品验证。")


if __name__ == "__main__":
    main()
