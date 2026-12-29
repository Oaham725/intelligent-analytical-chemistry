"""第6章选做实验：手性色谱保留时间里，手性信息和划分方式各起什么作用。

从仓库根目录运行（需要联网下载一次数据，约 2.5 MB）：
    python code/ch06_exercises/02_cmrt_chirality.py

数据是 Xu 等 (2023) 整理的 CMRT 手性色谱保留时间集。未确认原始数据的再分发许可，
所以原始 CSV 不随教材分发：脚本按固定提交下载到本机缓存目录并校验 SHA256，
写进仓库的只有统计结果，不含分子结构和逐条保留时间。
"""
from pathlib import Path
import argparse
import hashlib
import io
import itertools
import json
import re
import tempfile
import urllib.request

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from rdkit import Chem, RDLogger
from rdkit.Chem import Crippen, Descriptors, rdFingerprintGenerator, rdMolDescriptors
from rdkit.Chem.Scaffolds import MurckoScaffold
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import r2_score
from sklearn.model_selection import GroupKFold, KFold

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ch06 import COLORS, _use_cjk_font, save_svg, save_json, write_csv  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
COMMIT = 'd284767bf7f1f04b24f758211a1d8d70e82f52ed'
DATA_URL = ('https://raw.githubusercontent.com/woshixuhao/Retention-Time-Prediction-for-Chromatographic-'
            f'Enantioseparation/{COMMIT}/dataset/All_column_charity.csv')
DATA_SHA256 = '8ab096e9d9eb9d3e4da1a679a2df565eada69344c07f29c6ccc59b542e34dcc4'
CONDITIONS = ['Column', 'Speed', 'i-PrOH_proportion']
SPLIT_LABELS = {'row': '随机（按行）', 'molecule': '按分子', 'scaffold': '按骨架', 'literature': '按来源'}
MODEL_LABELS = {'conditions': '只用色谱条件', 'descriptors': '8 个描述符 + 条件', 'morgan_plain': '无手性 Morgan + 条件', 'morgan_chiral': '含手性 Morgan + 条件'}


def fetch(cache):
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / 'All_column_charity.csv'
    if not path.exists():
        print('下载', DATA_URL)
        with urllib.request.urlopen(DATA_URL, timeout=120) as response:
            path.write_bytes(response.read())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != DATA_SHA256:
        raise SystemExit(f'SHA256 不符：{digest}。请删除 {path} 后重试。')
    return path


def mirror_smiles(smiles):
    """把 @ 和 @@ 互换得到镜像候选的规范 SMILES。"""
    swapped = smiles.replace('@@', '\x00').replace('@', '@@').replace('\x00', '@')    # 占位符不能是 SMILES 字符
    mol = Chem.MolFromSmiles(swapped)
    return Chem.MolToSmiles(mol) if mol else None


def load(path):
    raw = pd.read_csv(path, index_col=0).drop(columns=['index'], errors='ignore')
    raw['RT'] = pd.to_numeric(raw.RT, errors='coerce')
    mols = [Chem.MolFromSmiles(s) for s in raw.SMILES]
    keep = np.array([m is not None for m in mols]) & (raw.RT > 0).to_numpy()
    # 格式筛选不保证 DOI 真实有效。未知来源无法用于按来源留出。
    valid = raw.Literature.str.fullmatch(r'10[.]\d+/\S+', na=False)
    keep &= valid.to_numpy()
    frame = raw[keep].reset_index(drop=True)
    mols = [m for m, k in zip(mols, keep) if k]
    frame['iso'] = [Chem.MolToSmiles(m) for m in mols]
    frame['flat'] = [Chem.MolToSmiles(m, isomericSmiles=False) for m in mols]
    frame['row_id'] = np.arange(len(frame))
    return raw, frame


def mirror_pairs(frame):
    """同一文献、同一色谱条件下成对报告的镜像候选。

    只收两个分子各有唯一保留时间的组；同一分子在同一文献记录条件匹配下出现多个不同保留时间时，
    无法判断哪一条和镜像配对，整组跳过并计数。
    """
    mirror = {s: mirror_smiles(s) for s in frame.iso.unique()}
    pairs, ambiguous = [], 0
    for key, group in frame.groupby(['flat'] + CONDITIONS + ['Literature']):
        if group.iso.nunique() != 2:
            continue
        a, b = sorted(group.iso.unique())
        if mirror[a] != b:
            continue
        rows = group.drop_duplicates(['iso', 'RT'])
        if len(rows) != 2:
            ambiguous += 1
            continue
        first, second = rows[rows.iso == a].iloc[0], rows[rows.iso == b].iloc[0]
        pairs.append({'flat': key[0], 'Column': key[1], 'Speed': key[2], 'i-PrOH_proportion': key[3],
                      'Literature': key[4], 'iso_a': a, 'iso_b': b, 'rt_a': first.RT, 'rt_b': second.RT,
                      'row_a': int(first.row_id), 'row_b': int(second.row_id)})
    return pd.DataFrame(pairs), ambiguous


def audit(raw, frame, pairs, ambiguous):
    """数据构成、重现性、文献间一致性，以及手性在指纹里是否可见。"""
    out = {'rows_raw': int(len(raw)), 'rows_used': int(len(frame)), 'columns': int(frame.Column.nunique()),
           'literature_sources': int(frame.Literature.nunique()),
           'stereo_smiles': int(frame.iso.nunique()), 'flat_smiles': int(frame.flat.nunique())}
    out['nonpositive_or_missing_rt'] = int((~(raw.RT > 0)).sum())
    out['invalid_source_rows'] = int((~raw.Literature.str.fullmatch(r'10[.]\d+/\S+', na=False)).sum())
    out['duplicate_rows'] = int(frame.duplicated(['iso','RT','Literature'] + CONDITIONS).sum())
    dlog_pair = (np.log10(pairs.rt_a) - np.log10(pairs.rt_b)).abs()
    dt = (pairs.rt_a - pairs.rt_b).abs()
    out['mirror_pairs'] = {'n': int(len(pairs)), 'groups_skipped_as_ambiguous': int(ambiguous),
                           'pairs_with_equal_RT': int((dt == 0).sum()),
                           'pairs_within_0.2_min': int((dt < 0.2).sum()),
                           'abs_dlogRT_median': float(dlog_pair.median()), 'abs_dRT_median_min': float(dt.median())}
    # 同一分子、记录条件匹配、不同文献：保留时间能重现到什么程度
    repeats = []
    for _, group in frame.groupby(['iso'] + CONDITIONS):
        by_paper = group.groupby('Literature').RT.mean()
        if len(by_paper) >= 2:
            repeats += [abs(np.log10(a) - np.log10(b)) for a, b in itertools.combinations(by_paper.values, 2)]
    repeats = np.array(repeats)
    out['cross_literature_repeats'] = {'n_pairs': int(len(repeats)), 'abs_dlogRT_median': float(np.median(repeats)),
                                       'abs_dlogRT_p90': float(np.quantile(repeats, 0.9))}
    out['mirror_pairs']['share_above_repeat_median'] = float((dlog_pair > np.median(repeats)).mean())
    out['mirror_pairs']['share_above_repeat_p90'] = float((dlog_pair > np.quantile(repeats, 0.9)).mean())
    # 同一对镜像候选在记录条件匹配时被多篇文献报告时，洗脱顺序是否一致
    signs = pairs.assign(sign=np.sign(pairs.rt_a - pairs.rt_b))
    signs = signs[signs.sign != 0]
    entries = disagree = 0
    by_column = {}
    for key, group in signs.groupby(['iso_a', 'iso_b'] + CONDITIONS):
        if group.Literature.nunique() < 2:
            continue
        entries += 1
        opposite = group.sign.nunique() > 1
        disagree += int(opposite)
        stats = by_column.setdefault(key[2], [0, 0])
        stats[0] += 1
        stats[1] += int(opposite)
    out['elution_order_across_literature'] = {
        'entries_reported_by_2_or_more_sources': entries, 'entries_with_opposite_order': disagree,
        'share_opposite': disagree / entries if entries else None,
        'by_column': {k: {'entries': v[0], 'opposite': v[1]} for k, v in sorted(by_column.items(), key=lambda kv: -kv[1][0])}}
    # 含手性的 Morgan 指纹在不同半径下能否区分每一对镜像候选
    unique = pairs.drop_duplicates(['iso_a', 'iso_b'])
    mols = {s: Chem.MolFromSmiles(s) for s in set(unique.iso_a) | set(unique.iso_b)}
    visibility = {}
    for radius in (1, 2, 3):
        gen = rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=2048, includeChirality=True)
        fps = {s: gen.GetFingerprint(m) for s, m in mols.items()}
        same = sum(fps[a] == fps[b] for a, b in zip(unique.iso_a, unique.iso_b))
        visibility[f'radius_{radius}'] = {'identical_fingerprints': int(same), 'share': same / len(unique)}
    out['chiral_morgan_on_mirror_pairs'] = {'unique_molecule_pairs': int(len(unique)), **visibility}
    return out


def features(frame):
    mols = [Chem.MolFromSmiles(s) for s in frame.iso]
    gen = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=True)
    bits = np.array([np.asarray(gen.GetFingerprint(m)) for m in mols], dtype=np.float32)
    plain_gen = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=False)
    plain = np.array([np.asarray(plain_gen.GetFingerprint(m)) for m in mols], dtype=np.float32)
    desc = np.array([[Descriptors.MolWt(m), Crippen.MolLogP(m), rdMolDescriptors.CalcTPSA(m),
                      rdMolDescriptors.CalcNumHBD(m), rdMolDescriptors.CalcNumHBA(m),
                      rdMolDescriptors.CalcNumRotatableBonds(m), rdMolDescriptors.CalcFractionCSP3(m),
                      rdMolDescriptors.CalcNumAromaticRings(m)] for m in mols], dtype=np.float32)
    cond = frame[['Speed', 'i-PrOH_proportion']].to_numpy(dtype=np.float32)
    return {'conditions': cond, 'descriptors': np.c_[desc, cond], 'morgan_plain': np.c_[plain, cond], 'morgan_chiral': np.c_[bits, cond]}


def model_for(name, seed, jobs):
    if name == 'conditions':
        return HistGradientBoostingRegressor(random_state=seed)
    return RandomForestRegressor(n_estimators=150, max_features='sqrt', random_state=seed, n_jobs=jobs)


def evaluate_column(frame, pairs, column, repeats, jobs):
    """单根色谱柱：4 种划分 × 4 种输入，每种划分换 repeats 次分组。"""
    part = frame[frame.Column == column].reset_index(drop=True)
    position = {old: new for new, old in enumerate(part.row_id)}
    col_pairs = pairs[(pairs.Column == column) & (pairs.rt_a != pairs.rt_b)]
    pair_rows = [(position[a], position[b], np.sign(ra - rb))
                 for a, b, ra, rb in zip(col_pairs.row_a, col_pairs.row_b, col_pairs.rt_a, col_pairs.rt_b)]
    x = features(part)
    y = np.log10(part.RT.to_numpy())
    scaffold = np.array([MurckoScaffold.MurckoScaffoldSmilesFromSmiles(s) or 'ACYCLIC' for s in part.flat])
    groups = {'molecule': part.flat.to_numpy(), 'scaffold': scaffold, 'literature': part.Literature.to_numpy()}
    rows = []
    for split in ['row', 'molecule', 'scaffold', 'literature']:
        for rep in range(repeats):
            if split == 'row':
                folds = list(KFold(5, shuffle=True, random_state=rep).split(y))
            else:
                folds = list(GroupKFold(5, shuffle=True, random_state=rep).split(y, groups=groups[split]))
            fold_of = np.zeros(len(y), int)
            for i, (_, test) in enumerate(folds):
                fold_of[test] = i
            overlap = 0
            for train, test in folds:
                if split != 'row':
                    assert not set(groups[split][train]) & set(groups[split][test])
                overlap += int(part.iso.iloc[test].isin(part.iso.iloc[train]).sum())
            for name in MODEL_LABELS:
                oof = np.zeros(len(y))
                for train, test in folds:
                    model = model_for(name, rep, jobs).fit(x[name][train], y[train])
                    oof[test] = model.predict(x[name][test])
                correct = total = 0.0
                for a, b, sign in pair_rows:
                    if split == 'row':          # 一对镜像必须同在测试折，才算一次洗脱顺序预测
                        continue
                    assert fold_of[a] == fold_of[b]
                    total += 1
                    diff = oof[a] - oof[b]
                    correct += 0.5 if diff == 0 else float(np.sign(diff) == sign)
                rows.append({'column': column, 'split': split, 'repeat': rep, 'model': name,
                             'iso_overlap_rows': overlap, 'n_rows': len(y), 'R2_logRT': float(r2_score(y, oof)),
                             'median_abs_error_min': float(np.median(np.abs(10 ** oof - part.RT.to_numpy()))),
                             'elution_order_accuracy': correct / total if total else np.nan,
                             'n_pairs_scored': int(total)})
            print(f'{column} {split} repeat {rep} done', flush=True)
    info = {'rows': int(len(part)), 'literature_sources': int(part.Literature.nunique()),
            'molecules_flat': int(part.flat.nunique()), 'scaffolds': int(len(set(scaffold))),
            'mirror_pairs': int(len(pair_rows)),
            'duplicate_rows': int(part.duplicated(['iso','RT','Literature'] + CONDITIONS).sum()),
            'chiral_equal_pairs': sum(int(np.array_equal(x['morgan_chiral'][i], x['morgan_chiral'][j])) for i,j,_ in pair_rows),
            'literature_iso_overlap': [v['iso_overlap_rows'] for v in rows if v['split']=='literature' and v['model']=='conditions']}
    return pd.DataFrame(rows), info


def summarize(metrics):
    return (metrics.groupby(['column', 'split', 'model'], sort=False)
            .agg(repeats=('R2_logRT', 'size'), R2_mean=('R2_logRT', 'mean'), R2_std=('R2_logRT', 'std'),
                 order_mean=('elution_order_accuracy', 'mean'), order_std=('elution_order_accuracy', 'std'),
                 n_pairs_scored=('n_pairs_scored', 'mean'),
                 median_abs_error_min=('median_abs_error_min', 'mean')).reset_index())


def plot(summary, column, figures):
    _use_cjk_font()
    part = summary[summary.column == column]
    splits = ['row', 'molecule', 'scaffold', 'literature']
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 4.0))
    styles = [('conditions', COLORS['muted'], 's'), ('descriptors', COLORS['orange'], 'o'), ('morgan_plain', '#13856e', '^'), ('morgan_chiral', COLORS['blue'], 'o')]
    for name, color, marker in styles:
        rows = part[part.model == name].set_index('split').loc[splits]
        axes[0].errorbar(range(len(splits)), rows.R2_mean, yerr=rows.R2_std, color=color, marker=marker, markersize=7,
                         linewidth=2, capsize=3, markeredgecolor='white', markeredgewidth=1.2, label=MODEL_LABELS[name])
    axes[0].set_xticks(range(len(splits)), [SPLIT_LABELS[s] for s in splits])
    axes[0].set_ylabel('log 保留时间的 R²')
    axes[0].set_ylim(-0.05, 0.85)
    fig.legend(frameon=False, fontsize=9, loc='upper center', ncol=4)
    order_splits = splits[1:]
    for name, color, marker in styles[2:]:
        rows = part[part.model == name].set_index('split').loc[order_splits]
        axes[1].errorbar(range(len(order_splits)), rows.order_mean, yerr=rows.order_std, color=color, marker=marker,
                         markersize=7, linewidth=2, capsize=3, markeredgecolor='white', markeredgewidth=1.2)
    axes[1].axhline(0.5, color=COLORS['muted'], linestyle=(0, (4, 3)), linewidth=1)
    axes[1].text(len(order_splits) - 0.55, 0.5 + 0.008, '随机猜测', ha='right', va='bottom', fontsize=9, color=COLORS['ink2'])
    axes[1].set_xticks(range(len(order_splits)), [SPLIT_LABELS[s] for s in order_splits])
    axes[1].set_xlim(-0.4, len(order_splits) - 0.5)
    axes[1].set_ylim(0.4, 0.9)
    axes[1].set_ylabel('顺序得分')
    for ax in axes:
        ax.grid(axis='y', color=COLORS['grid'], linewidth=0.8)
        ax.set_axisbelow(True)
    fig.tight_layout(rect=(0, 0, 1, 0.90))
    save_svg(fig, figures / 'fig-cmrt-splits.svg')


def write_report(audit_info, column_info, summary, output):
    a = audit_info
    lines = ['| 色谱柱 | 划分 | 输入 | R²（log 保留时间） | 顺序得分 | 计入的镜像对 |', '|---|---|---|---|---|---|']
    for r in summary.itertuples():
        order = '—' if np.isnan(r.order_mean) or r.split == 'row' else f'{r.order_mean:.3f} ± {r.order_std:.3f}'
        pairs = '—' if r.split == 'row' else f'{r.n_pairs_scored:.0f}'
        lines.append(f'| {r.column} | {SPLIT_LABELS[r.split]} | {MODEL_LABELS[r.model]} | {r.R2_mean:.3f} ± {r.R2_std:.3f} | {order} | {pairs} |')
    cols = '；'.join(f"{k}：{v['rows']} 行，{v['literature_sources']} 个文献来源，{v['mirror_pairs']} 对镜像" for k, v in column_info.items())
    e, m, c = a['elution_order_across_literature'], a['mirror_pairs'], a['cross_literature_repeats']
    v = a['chiral_morgan_on_mirror_pairs']
    by_col = '；'.join(f"{k} {x['opposite']}/{x['entries']}" for k, x in e['by_column'].items())
    diagnostics = '。'.join(f"{k} 保留重复行 {v['duplicate_rows']} 条，半径 2 手性位型相同 {v['chiral_equal_pairs']}/{v['mirror_pairs']} 对；按来源分组各轮训练中已见相同立体身份的测试行数为 {v['literature_iso_overlap']}" for k,v in column_info.items())
    text = f'''# 第6章选做实验：手性色谱保留时间

本页由 `code/ch06_exercises/02_cmrt_chirality.py` 生成。数据是 [Xu 等 (2023)](https://doi.org/10.1038/s41467-023-38853-3) 整理的 CMRT 数据集，脚本按提交 `{COMMIT[:12]}` 下载并校验 SHA256（`{DATA_SHA256}`）。本例未确认原始数据的再分发许可，所以这里只保存统计结果，不保存分子结构和逐条保留时间。

## 数据构成

- 论文报告 25,847 条、644 篇、11,720 对。快照 {a['rows_raw']} 行，排除非正或缺失时间 {a['nonpositive_or_missing_rt']} 行及来源格式异常 {a['invalid_source_rows']} 行（标签 s），使用 {a['rows_used']} 行。论文与快照的差异原因未明。{a['columns']} 种色谱柱，{a['literature_sources']} 个 DOI 格式的标签；{a['stereo_smiles']} 个立体 SMILES，去掉立体后是 {a['flat_smiles']} 个。字段只有 SMILES、保留时间、流速、异丙醇比例、文献 DOI 和色谱柱；没有柱温和死时间，所以算不出保留因子。
- 同一来源、记录条件匹配时成对报告、且各有唯一保留时间的镜像候选共 {m['n']} 对（另有 {m['groups_skipped_as_ambiguous']} 组因同一分子出现多个保留时间而跳过）。其中保留时间相同的有 {m['pairs_with_equal_RT']} 对，相差不到 0.2 min 的有 {m['pairs_within_0.2_min']} 对。时间不同不足以证明基线分离。
- 一对镜像候选的 |Δlog RT| 中位数是 {m['abs_dlogRT_median']:.3f}。同一分子在记录条件匹配的不同文献里的 |Δlog RT| 中位数是 {c['abs_dlogRT_median']:.3f}（{c['n_pairs']} 对），第 90 百分位是 {c['abs_dlogRT_p90']:.3f}。超过后者中位数的镜像对占 {m['share_above_repeat_median']:.1%}，超过第 90 百分位的占 {m['share_above_repeat_p90']:.1%}。
- 同一对镜像候选在记录条件匹配时被至少两个文献来源报告的有 {e['entries_reported_by_2_or_more_sources']} 条，其中 {e['entries_with_opposite_order']} 条（{e['share_opposite']:.1%}）在不同文献里洗脱顺序相反。按色谱柱（相反/总数）：{by_col}。相反的原因可能是原文的构型指认，也可能是数据整理，这里分不开。
- 含手性的 Morgan 指纹（2048 位）在 {v['unique_molecule_pairs']} 对不同的镜像候选上仍然完全相同的比例：半径 1 是 {v['radius_1']['share']:.1%}，半径 2 是 {v['radius_2']['share']:.1%}，半径 3 是 {v['radius_3']['share']:.1%}。

匹配键为柱型、流速、异丙醇比例。每个来源内要求同去立体式下恰有两个立体式，反转全部已标注四面体中心后互配，各有唯一 RT。按有序立体式对跨来源比较，组内出现任一反向即记冲突。跨来源差异不能用作测量重复性或得分上限。同一结构与条件下先按来源求 RT 均值，再对来源两两比较。

## 划分方式与输入

{diagnostics}。全库同立体式、RT、来源和记录条件重复的后续行有 {a['duplicate_rows']} 条；无法判定是否独立测量，回归按行等权保留，顺序按候选对计一次。

按行仅作泄漏对照。其余按去立体 SMILES（也合并 E/Z 和非对映体）、Murcko 骨架或来源标签分组。来源留出不保证新结构或新实验室。每次汇总五折折外预测求 R²，重复间样本标准差含划分和拟合随机性。顺序正确、并列、相反各计 1、0.5、0 分。

{cols}。目标是 log10(保留时间/min)。每种划分做 5 折，分组方式换 {int(summary.repeats.max())} 次；表中是这几次的均值和标准差。“随机（按行）”会把一对镜像分到训练和测试两侧，所以不计洗脱顺序。描述符不含立体信息，对一对镜像给出相同的预测，洗脱顺序按 0.5 计。

{chr(10).join(lines)}

结构模型采用随机森林 150 棵树、max_features = sqrt；只用色谱条件的模型是 HistGradientBoostingRegressor（默认参数，仅设种子）。超参数没有调。原论文用的是 90/5/5 随机划分，这里的数字不能和原论文直接比较。
'''
    (output / 'README.md').write_text(text, encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--cache', type=Path, default=Path(tempfile.gettempdir()) / 'iac-ch06-cmrt')
    parser.add_argument('--columns', nargs='+', default=['ADH', 'ODH'])
    parser.add_argument('--repeats', type=int, default=5)
    parser.add_argument('--jobs', type=int, default=2)
    parser.add_argument('--output', type=Path, default=ROOT / 'resources' / 'annual' / '2026-2027' / 'results' / 'ch06' / 'cmrt')
    parser.add_argument('--figures', type=Path, default=ROOT / 'assets' / 'ch06')
    args = parser.parse_args()
    RDLogger.DisableLog('rdApp.*')
    raw, frame = load(fetch(args.cache))
    pairs, ambiguous = mirror_pairs(frame)
    audit_info = audit(raw, frame, pairs, ambiguous)
    args.output.mkdir(parents=True, exist_ok=True)
    save_json(args.output / 'audit.json', audit_info)
    print(json.dumps(audit_info, ensure_ascii=False, indent=1))
    all_metrics, column_info = [], {}
    for column in args.columns:
        metrics, info = evaluate_column(frame, pairs, column, args.repeats, args.jobs)
        all_metrics.append(metrics)
        column_info[column] = info
    metrics = pd.concat(all_metrics, ignore_index=True)
    summary = summarize(metrics)
    write_csv(metrics, args.output / 'metrics.csv')
    write_csv(summary, args.output / 'summary.csv')
    save_json(args.output / 'columns.json', column_info)
    # 让图表与发布的数值精度一致。
    summary = pd.read_csv(args.output / 'summary.csv')
    write_report(audit_info, column_info, summary, args.output)
    args.figures.mkdir(parents=True, exist_ok=True)
    plot(summary, args.columns[0], args.figures)
    print(summary.round(3).to_string(index=False))


if __name__ == '__main__':
    main()
