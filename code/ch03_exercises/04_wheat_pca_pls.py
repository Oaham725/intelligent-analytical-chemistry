"""Chapter 3: hand calculation, SVD check, and a separate grouped validation exercise.

All observations are generated here, not experimental grain spectra.
Run from the repository root:
    python code/ch03_exercises/04_wheat_pca_pls.py --out wheat_results
Or from this directory:
    python 04_wheat_pca_pls.py --out results
Needs numpy and scikit-learn. A fixed seed makes the generated data reproducible.
"""
import argparse
import csv
from pathlib import Path

import numpy as np
from numpy.testing import assert_allclose as close
from sklearn.cross_decomposition import PLSRegression
from sklearn.decomposition import PCA
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import make_pipeline


def write_table(path, header, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def metrics(y, pred):
    err = np.asarray(pred).ravel() - y
    rmse, bias = float(np.sqrt(np.mean(err**2))), float(np.mean(err))
    return (0. if rmse < 1e-12 else rmse), (0. if abs(bias) < 1e-12 else bias)


def check_svd(raw):
    # 中心化后仅按有效列数比较。随机矩阵与教学矩阵的非零奇异值互异。
    x = raw - raw.mean(axis=0)
    u, s, vt = np.linalg.svd(x, full_matrices=False)
    p, t = vt.T.copy(), u * s
    ref = PCA(svd_solver="full").fit(raw)
    left = ref.transform(raw)
    # 每列载荷和同一列得分须一起变号。重根时应直接比较子空间。
    sign = np.where((p * ref.components_.T).sum(axis=0) < 0, -1., 1.)
    close(s, ref.singular_values_, atol=1e-11)
    close(p * sign, ref.components_.T, atol=1e-10)
    close(t * sign, left, atol=1e-10)
    close(s**2 / (len(raw)-1), ref.explained_variance_, atol=1e-11)
    for a in range(len(s)+1):
        approx = t[:, :a] @ p[:, :a].T
        close(np.sum((x-approx)**2), np.sum(s[a:]**2), atol=1e-11)
        close(approx, left[:, :a] @ ref.components_[:a], atol=1e-10)
    return s, p, t


def model(name, k):
    if name == "MLR":
        return LinearRegression()
    if name == "PCR":
        return make_pipeline(PCA(n_components=k, svd_solver="full"), LinearRegression())
    if name == "PLS":
        return PLSRegression(n_components=k, scale=False)
    raise ValueError(name)


def synth(bg, protein):
    # 输入 b 和干基蛋白百分数，输出两通道无量纲表观吸光度。
    d = .02 * (protein - 12)
    return np.column_stack((.4 + bg + d, .4 + bg - d))


def inverse_demo():
    # 直接解线性方程组，不显式算逆。退化时区分无穷多解与无精确解。
    for delta, eps in ((.04, .01), (.01, .01), (.04, 0.), (0., 0.), (0., .01)):
        mat = np.array([[1., 1.], [1., 1. + delta]])
        obs = np.array([2., 2. + delta + eps])
        if delta == 0.:
            assert np.linalg.matrix_rank(mat) == 1
            assert np.linalg.matrix_rank(np.column_stack((mat, obs))) == 1 + int(eps != 0)
        else:
            close(np.linalg.solve(mat, obs), [1-eps/delta, 1+eps/delta], atol=1e-12)


def example(out):
    inverse_demo()
    check_svd(np.random.default_rng(307).normal(size=(20, 6)))
    y = np.array([11., 13., 11., 13.])
    raw = synth(np.repeat([-.20, .20], 2), y)
    mu = raw.mean(axis=0)
    x = raw - mu
    s, p, t = check_svd(raw)
    # 固定与正文相同的符号，便于逐项抄算。
    sign = np.where(p[0] < 0, -1., 1.)
    p *= sign
    t *= sign
    close(s**2, [.32, .0032])
    close(x.T @ (y-y.mean()), [.08, -.08])
    close(p, np.array([[1, 1], [1, -1]])/np.sqrt(2))
    rank1 = t[:, :1] @ p[:, :1].T + mu
    close(rank1[:2], .20)
    close(np.sqrt(np.mean((raw-rank1)**2)), .02)
    write_table(out/"scores.csv",
                ["id","y_pct","x1","x2","t1","t2","rank1_x1","rank1_x2"],
                [[f"S{i+1}", y[i], *np.round(raw[i], 6), *np.round(t[i], 10),
                  *np.round(rank1[i], 6)] for i in range(4)])
    print(f"PC1 = {100*s[0]**2/(s@s):.2f}%, SSE_X(1) = {s[1]**2:.4f}, RMSE_X(1) = 0.020")
    ref = np.array([11.5, 12.5, 11.5, 12.5])
    test = synth(np.repeat([-.10, .10], 2), ref)
    algs = [(name, k, model(name, k).fit(raw, y))
            for name, k in (("PCR", 1), ("PCR", 2), ("PLS", 1))]
    rows, detail, diag = [], [], []
    for label, shift in [("original", [0., 0.]), ("common", [.02, .02]),
                         ("opposite", [.01, -.01])]:
        obs = test + shift
        predictions = []
        for name, k, fit in algs:
            pred = fit.predict(obs).ravel()
            predictions.append(pred)
            expected = np.full(4, 12.) if (name, k)==("PCR", 1) else ref + (0.5 if label=="opposite" else 0)
            close(pred, expected, atol=1e-10)
            rmse, bias = metrics(ref, pred)
            rows.append([label, name, k, round(rmse, 8), round(bias, 8)])
            print(f"{label:10s} {name}({k})  RMSEP={rmse:.2f} pp  Bias={bias:+.2f} pp")
        for j, v in enumerate(obs):
            detail.append([label, f"T{j+1}", *np.round(v, 5), ref[j],
                           *[round(a[j], 5) for a in predictions]])
        # 传承题的监控模型只保留 PC1，独立于负责定量的 PLS。
        z = obs[0] - mu
        score = z @ p[:, 0]
        q = np.sum((z-score*p[:, 0])**2)
        tsq = score**2 / (s[0]**2/3)
        diag.append([label, round(tsq, 8), round(q, 8), round(predictions[2][0]-ref[0], 6)])
    close(diag[0][1:], [.1875, .0002, 0.], atol=1e-12)
    close(diag[2][1:], [.1875, .0, .50], atol=1e-12)
    write_table(out/"errors.csv", ["scenario","method","A","RMSEP_pp","Bias_pp"], rows)
    write_table(out/"predictions.csv",
                ["scenario","id","x1","x2","ref_pct","PCR1_pct","PCR2_pct","PLS1_pct"], detail)
    write_table(out/"T1.csv", ["scenario","T2","Q","PLS_error_pp"], diag)


def grouped_exercise(out):
    """独立扩展。6 批 × 16 份样品，各扫 2 次取均值。所有组在内外层均按批次划分。"""
    rng = np.random.default_rng(32026)
    g = np.repeat(np.arange(6), 16)
    y = rng.uniform(10.5, 13.5, len(g))
    b = rng.uniform(-.17, .17, len(g)) + np.linspace(-.035, .035, 6)[g]
    # 8 通道为同一背景叠加一项弱响应。批次小扰动、独立扫描噪声另行生成。
    direction = np.array([1., -1., .8, -.8, .6, -.6, .4, -.4])
    raw = .4 + b[:, None] + .02*(y[:, None]-12)*direction
    raw += rng.normal(0, .0018, size=(6, 8))[g]
    x = (raw[:, None, :] + rng.normal(0, .004, (len(g), 2, 8))).mean(axis=1)
    check_svd(x)
    write_table(out/"grouped_samples.csv", ["batch","protein_pct"]+[f"x{j+1}" for j in range(8)],
                [[int(gi+1), yi, *xi] for gi,yi,xi in zip(g,y,x)])
    rows = []
    logo = LeaveOneGroupOut()
    for tr, te in logo.split(x, y, g):
        assert not set(g[tr]) & set(g[te])
        # 内层只见外层训练样品。MLR 无潜变量，PCR/PLS 各自在内层选 k。
        for name in ["MLR","PCR","PLS"]:
            ks = [0] if name=="MLR" else range(1, 6)
            losses = []
            for k in ks:
                err = []
                for ia, ib in logo.split(x[tr], y[tr], g[tr]):
                    a, val = tr[ia], tr[ib]
                    assert not set(g[a]) & set(g[val])
                    f = model(name, k).fit(x[a], y[a])
                    err.extend(f.predict(x[val]).ravel()-y[val])
                losses.append(np.mean(np.square(err)))
            best = ks[int(np.argmin(losses))]
            fitted = model(name, best).fit(x[tr], y[tr])
            rmse, bias = metrics(y[te], fitted.predict(x[te]))
            rows.append([int(g[te[0]]+1), name, best if best else "", round(rmse,6), round(bias,6)])
    assert len(rows) == 18
    write_table(out/"nested_cv.csv", ["held_out_batch","model","A","RMSE_outer_pp","Bias_outer_pp"], rows)
    # 独立生成两个诊断样品。用训练集经验分位数演示，不作通用阈值。
    f = PCA(n_components=2, svd_solver="full").fit(x)
    def distances(a):
        z = f.transform(a)
        return np.column_stack(((z**2/f.explained_variance_).sum(axis=1),
                                ((a - f.inverse_transform(z))**2).sum(axis=1)))
    threshold = np.quantile(distances(x), .99, axis=0)
    v = np.eye(8)[0]
    v -= (v @ f.components_.T) @ f.components_
    challenge = f.mean_ + np.vstack([.92*f.components_[0], .053*v/np.linalg.norm(v)])
    ds = distances(challenge)
    flags = ds > threshold
    assert flags.tolist() == [[True, False], [False, True]]
    write_table(out/"domain.csv", ["case","T2","Q","T2_flag","Q_flag"],
                [["demo_threshold_99pct",*threshold,"",""],
                 ["extreme_score", *ds[0], *flags[0]],["new_shape", *ds[1], *flags[1]]])
    plot(out, rows)
    (out/"interpretation.txt").write_text(
        "全部为合成教学数据。误差方向为预测减参考，pp 表示蛋白质量分数的百分点。\n"
        "T1 维护前后从 11.5% 变为 12.0% 的预测，参考值仍为 11.5%。通道差被改写，"
        "Q 降为零也不能保证预测正确。用稳定质控样和参考法检查。\n"
        "扩展练习的 extreme_score 沿已知方向走得过远，T² 报警。new_shape 含模型外的新结构，"
        "Q 报警。两者都应复测和核查原始谱，不能仅凭报警删除样品。\n"
        "各批验证误差来自独立的八通道模拟，与正文四份样品、文献数据分开。"
        "诊断阈值仅为该模拟的经验分位数。\n", encoding="utf-8")


def plot(out, rows):
    # 无额外绘图库。三个模型对同一外层测试批的均方根误差。
    high = max(r[3] for r in rows) * 1.20
    a = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="440" viewBox="0 0 900 440">',
         '<title>合成八通道光谱，按批次做外层验证的预测误差</title>',
         '<rect width="900" height="440" fill="white"/>',
         '<g font-family="Noto Sans CJK SC,Microsoft YaHei,sans-serif" font-size="18" fill="#193444">',
         '<text x="33" y="34" font-size="23">留出一个批次时的预测误差（合成数据）</text>',
         '<text x="33" y="68">RMSE / 百分点</text>']
    for j in range(5):
        y0 = 367-66*j
        a += [f'<path d="M85 {y0}H865" stroke="#d6e2e6"/>',
              f'<text x="77" y="{y0+6}" text-anchor="end">{high*j/4:.3f}</text>']
    for n in range(6):
        a.append(f'<text x="{150+130*n}" y="400" text-anchor="middle">第 {n+1} 批</text>')
    for j,(m,c) in enumerate(zip(["MLR","PCR","PLS"], ["#305776","#bc581e","#1b8175"])):
        a.append(f'<rect x="{549+j*106}" y="49" width="22" height="18" fill="{c}"/>')
        a.append(f'<text x="{577+j*106}" y="65">{m}</text>')
        for n,_,k,e,_ in (r for r in rows if r[1]==m):
            h = 264*e/high
            x0 = 150+130*(n-1)+28*(j-1)-12
            a.append(f'<rect x="{x0}" y="{367-h}" width="24" height="{h}" fill="{c}"><title>{m} {e:.5f} pp</title></rect>')
    (out/"grouped_rmse.svg").write_text("\n".join(a+['</g></svg>']), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="G03 小麦近红外定量合成练习")
    parser.add_argument("--out", type=Path, default=Path("wheat_results"))
    dest = parser.parse_args().out
    dest.mkdir(parents=True, exist_ok=True)
    example(dest)
    grouped_exercise(dest)
    print("Checks passed. Output:", dest)
