"""Precompute compact teaching data for chapter 3 extra interactive labs.

Run from the repository root:
    python code/ch03_exercises/build_labs_data.py
"""
import json
from pathlib import Path

import numpy as np
from sklearn.cross_decomposition import PLSRegression
from sklearn.decomposition import PCA
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import KFold, LeaveOneGroupOut
from sklearn.pipeline import make_pipeline

DATA_JS = Path(__file__).resolve().parents[2] / "assets" / "js" / "ch03-extra-data.js"


def pcr(k):
    return make_pipeline(PCA(n_components=k, svd_solver="full"), LinearRegression())


def pls(k):
    return PLSRegression(n_components=k, scale=False)


def metrics(y, pred):
    err = np.asarray(pred).ravel() - np.asarray(y)
    rmse = float(np.sqrt(np.mean(err**2)))
    bias = float(np.mean(err))
    return (0.0 if rmse < 1e-12 else rmse), (0.0 if abs(bias) < 1e-12 else bias)


def make_batch_data():
    # 与 04_wheat_pca_pls.py 的 grouped_exercise() 完全一致。
    rng = np.random.default_rng(32026)
    g = np.repeat(np.arange(6), 16)
    y = rng.uniform(10.5, 13.5, len(g))
    b = rng.uniform(-0.17, 0.17, len(g)) + np.linspace(-0.035, 0.035, 6)[g]
    direction = np.array([1.0, -1.0, 0.8, -0.8, 0.6, -0.6, 0.4, -0.4])
    raw = 0.4 + b[:, None] + 0.02 * (y[:, None] - 12) * direction
    raw += rng.normal(0, 0.0018, size=(6, 8))[g]
    x = (raw[:, None, :] + rng.normal(0, 0.004, (len(g), 2, 8))).mean(axis=1)
    return g, y, x


def batch_results():
    g, y, x = make_batch_data()
    result = {"meta": {"n_samples": len(g), "n_batches": 6, "per_batch": 16, "channels": 8, "scans": 2}}
    result["models"] = {}
    logo = LeaveOneGroupOut()
    folds = list(logo.split(x, y, g))
    random_folds = list(KFold(n_splits=5, shuffle=True, random_state=7).split(x, y))
    # 每折验证集中，有多少比例的样品其批次也在该折训练集里。
    leak = []
    for tr, va in random_folds:
        leak.extend(np.isin(g[va], np.unique(g[tr])).tolist())
    result["random_leak_fraction"] = float(np.mean(leak))
    result["random_fold_seed"] = 7
    for name, factory in (("PCR", pcr), ("PLS", pls)):
        ens = {}
        group_by_a, random_by_a = [], []
        for a in range(1, 6):
            # 按批次留出：每批单独拟合/预测。
            per_batch = []
            errs = []
            for b in range(6):
                tr = g != b
                va = g == b
                fit = factory(a).fit(x[tr], y[tr])
                pred = fit.predict(x[va]).ravel()
                errs.extend(pred - y[va])
                rmse, bias = metrics(y[va], pred)
                per_batch.append({"batch": b + 1, "rmse": rmse, "bias": bias})
            group_by_a.append({
                "A": a,
                "rmse": float(np.sqrt(np.mean(np.square(errs)))),
                "bias": float(np.mean(errs)),
                "by_batch": per_batch,
            })
            # 随机 5 折：样品层面划分，允许同批样品出现在训练和验证两侧。
            errs = []
            for tr, va in random_folds:
                fit = factory(a).fit(x[tr], y[tr])
                errs.extend(fit.predict(x[va]).ravel() - y[va])
            random_by_a.append({
                "A": a,
                "rmse": float(np.sqrt(np.mean(np.square(errs)))),
                "bias": float(np.mean(errs)),
            })
        # 嵌套：外层每次留一批，内层在其余 5 批里选 A，再回到外层验证。
        nested_rows = []
        nested_errs = []
        for tr, te in folds:
            losses = []
            for a in range(1, 6):
                inner_err = []
                for ia, iv in LeaveOneGroupOut().split(x[tr], y[tr], g[tr]):
                    fit = factory(a).fit(x[tr][ia], y[tr][ia])
                    inner_err.extend(fit.predict(x[tr][iv]).ravel() - y[tr][iv])
                losses.append(np.mean(np.square(inner_err)))
            best = int(np.argmin(losses)) + 1
            fit = factory(best).fit(x[tr], y[tr])
            pred = fit.predict(x[te]).ravel()
            nested_errs.extend(pred - y[te])
            rmse, bias = metrics(y[te], pred)
            nested_rows.append({"batch": int(g[te][0] + 1), "A": best, "rmse": rmse, "bias": bias})
        ens["group"] = group_by_a
        ens["random"] = random_by_a
        ens["nested"] = {
            "rmse": float(np.sqrt(np.mean(np.square(nested_errs)))),
            "bias": float(np.mean(nested_errs)),
            "rows": nested_rows,
        }
        result["models"][name] = ens
    return result


def make_grouped_pca():
    g, y, x = make_batch_data()
    f = PCA(n_components=2, svd_solver="full").fit(x)
    z = f.transform(x)
    t2 = np.sum(z**2 / f.explained_variance_, axis=1)
    q = np.sum((x - f.inverse_transform(z)) ** 2, axis=1)
    threshold = np.quantile(np.column_stack([t2, q]), 0.99, axis=0)
    # 选一个正常样品：两统计量都在阈值内，且到两阈值相对位置较居中。
    rel = np.column_stack([t2 / threshold[0], q / threshold[1]])
    valid = np.where((t2 <= threshold[0]) & (q <= threshold[1]))[0]
    idx = int(valid[np.argmin(np.abs(rel[valid].sum(axis=1) - 1.0))]) if len(valid) else 0
    v = np.eye(8)[0]
    v -= (v @ f.components_.T) @ f.components_
    challenge = f.mean_ + np.vstack([0.92 * f.components_[0], 0.053 * v / np.linalg.norm(v)])
    dz = f.transform(challenge)
    dq = np.sum((challenge - f.inverse_transform(dz)) ** 2, axis=1)
    dt2 = np.sum(dz**2 / f.explained_variance_, axis=1)
    challenge_both = f.mean_ + 0.92 * f.components_[0] + 0.053 * v / np.linalg.norm(v)
    dz_both = f.transform(challenge_both[None, :])
    dq_both = float(np.sum((challenge_both - f.inverse_transform(dz_both)) ** 2))
    dt2_both = float(np.sum(dz_both**2 / f.explained_variance_))
    points = [
        {"id": "normal", "label": "正常样品", "T2": float(t2[idx]), "Q": float(q[idx]),
         "T2_flag": bool(t2[idx] > threshold[0]), "Q_flag": bool(q[idx] > threshold[1])},
        {"id": "extreme_score", "label": "沿已知方向走极端", "T2": float(dt2[0]), "Q": float(dq[0]),
         "T2_flag": bool(dt2[0] > threshold[0]), "Q_flag": bool(dq[0] > threshold[1])},
        {"id": "new_shape", "label": "新峰 / 新轮廓", "T2": float(dt2[1]), "Q": float(dq[1]),
         "T2_flag": bool(dt2[1] > threshold[0]), "Q_flag": bool(dq[1] > threshold[1])},
        {"id": "both", "label": "既极端又是新轮廓", "T2": dt2_both, "Q": dq_both,
         "T2_flag": bool(dt2_both > threshold[0]), "Q_flag": bool(dq_both > threshold[1])},
    ]
    t1 = {
        "original": {"T2": 0.1875, "Q": 0.0002, "PLS_error_pp": 0.0},
        "opposite": {"T2": 0.1875, "Q": 0.0, "PLS_error_pp": 0.5},
    }
    return {
        "threshold": {"T2": float(threshold[0]), "Q": float(threshold[1]),
                      "label": "该演示训练集 99% 经验分位（仅供教学）"},
        "points": points,
        "t1": t1,
    }


def pca_view(x, dates, ys):
    xc = x - x.mean(axis=0)
    u, s, vt = np.linalg.svd(xc, full_matrices=False)
    scores = u * s
    loadings = vt.T
    # 让 PC1 沿日期正方向、PC2 沿蛋白正方向；没有相应变化时退回载荷和为正。
    c1 = float(np.corrcoef(scores[:, 0], dates)[0, 1])
    if abs(c1) > 0.05:
        if c1 < 0:
            scores[:, 0] *= -1
            loadings[:, 0] *= -1
    elif loadings[:, 0].sum() < 0:
        scores[:, 0] *= -1
        loadings[:, 0] *= -1
    c2 = float(np.corrcoef(scores[:, 1], ys)[0, 1])
    if abs(c2) > 0.05:
        if c2 < 0:
            scores[:, 1] *= -1
            loadings[:, 1] *= -1
    elif loadings[:, 1].sum() < 0:
        scores[:, 1] *= -1
        loadings[:, 1] *= -1
    ratio = s**2 / np.sum(s**2)
    return {
        "explained": [float(v) for v in ratio[:3]],
        "scores": [[float(v) for v in row] for row in scores[:, :2]],
        "loadings": {
            "pc1": [float(v) for v in loadings[:, 0]],
            "pc2": [float(v) for v in loadings[:, 1]],
        },
        "corr": {
            "pc1_date": float(np.corrcoef(scores[:, 0], dates)[0, 1]),
            "pc1_y": float(np.corrcoef(scores[:, 0], ys)[0, 1]),
            "pc2_date": float(np.corrcoef(scores[:, 1], dates)[0, 1]),
            "pc2_y": float(np.corrcoef(scores[:, 1], ys)[0, 1]),
        },
    }


def make_pca_wheat():
    rng = np.random.default_rng(20261224)
    background = np.ones(8)
    analyte = np.array([0.0, 0.0, 1.0, 0.5, 0.0, 0.0, 0.0, 0.0])
    rows = []
    for date in (0, 1):
        b = -0.2 if date == 0 else 0.2
        for y in (11.0, 11.7, 12.3, 13.0):
            for _ in range(2):
                d = 0.02 * (y - 12.0)
                row = 1.0 + b * background + d * analyte + rng.normal(0, 0.004, 8)
                rows.append((date, y, row))
    dates = np.array([r[0] for r in rows])
    ys = np.array([r[1] for r in rows])
    x = np.vstack([r[2] for r in rows])
    base = pca_view(x, dates, ys)
    samples = [
        {"date": int(dates[i]), "y": float(ys[i]), "score1": float(base["scores"][i][0]),
         "score2": float(base["scores"][i][1])}
        for i in range(len(rows))
    ]
    # 背景幅度 0–1：0 去掉日期背景，1 是正文生成时的原始数据。
    grid = []
    for scale in [round(0.01 * i, 2) for i in range(101)]:
        scaled = x.copy()
        for i, (date, _, row) in enumerate(rows):
            b = -0.2 if date == 0 else 0.2
            scaled[i] = row + (scale - 1.0) * b * background
        view = pca_view(scaled, dates, ys)
        grid.append({"scale": scale, **view})
    return {
        **base,
        "samples": samples,
        "grid": grid,
        "grid_scales": [entry["scale"] for entry in grid],
    }


def make_permutation_data():
    # 12 个独立样本、2 个通道；y 由通道差决定，背景与 y 交叉。
    rows = []
    rng = np.random.default_rng(20261224)
    noise_rng = np.random.default_rng(20261225)
    yvals = [11.0, 11.4, 11.8, 12.2, 12.6, 13.0, 11.1, 11.5, 11.9, 12.3, 12.7, 13.0]
    for i, y in enumerate(yvals):
        b = -0.2 if i % 2 == 0 else 0.2
        d = 0.02 * (y - 12.0)
        x1 = 0.4 + b + d + rng.normal(0, 0.001)
        x2 = 0.4 + b - d + rng.normal(0, 0.001)
        rows.append({"id": f"S{i + 1}", "b": b, "y": float(y), "x1": float(x1), "x2": float(x2)})
    noise = noise_rng.normal(0, 1, len(rows))
    for i, row in enumerate(rows):
        row["noise"] = float(noise[i])
    folds = [[0, 4, 8], [1, 5, 9], [2, 6, 10], [3, 7, 11]]
    return {"samples": rows, "folds": folds}


def main():
    data = {
        "meta": {
            "chapter": 3,
            "title": "化学计量学：额外互动实验",
            "note": "全部为合成教学数据；阈值和经验分位不作为生产限值。",
        },
        "batch": batch_results(),
        "domain": make_grouped_pca(),
        "pca": make_pca_wheat(),
        "permutation": make_permutation_data(),
    }
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    DATA_JS.parent.mkdir(parents=True, exist_ok=True)
    DATA_JS.write_text(
        "(function(root){var data=" + payload + ";"
        "if(typeof module==='object'&&module.exports){module.exports=data;}"
        "else{root.IAC_CH03_EXTRA_DATA=data;}})(typeof window!=='undefined'?window:globalThis);\n",
        encoding="utf-8", newline="\n",
    )
    print("wrote", DATA_JS, DATA_JS.stat().st_size)
    # 简单诊断，便于设计时核对。
    for name in ("PCR", "PLS"):
        m = data["batch"]["models"][name]
        print(name, "group", [round(v["rmse"], 4) for v in m["group"]],
              "random", [round(v["rmse"], 4) for v in m["random"]],
              "nested", round(m["nested"]["rmse"], 4),
              [(r["batch"], r["A"]) for r in m["nested"]["rows"]])
    print("leak", round(data["batch"]["random_leak_fraction"], 3))
    print("domain", list(data["domain"]))
    print("pca explained", data["pca"]["explained"], data["pca"]["corr"])
    print("permutation", len(data["permutation"]["samples"]))


if __name__ == "__main__":
    main()
