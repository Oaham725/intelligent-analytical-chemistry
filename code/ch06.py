"""第6章代码实践：分子表示与结构—性质关系（ESOL 水溶解度实验）

从仓库根目录运行：
    python code/ch06.py
    python code/ch06_exercises/test_ch06.py -v

本脚本完成原教学框架的三个 TODO：
1. 用开放实测数据（ESOL，Delaney 2004）替换合成输入，输出分子式、规范 SMILES、
   描述符、指纹、二维图和计算构象；
2. 按 Bemis–Murcko 骨架分组留出测试集，与按分子身份随机留出对照，各重复 30 次；
3. 输出异构体混淆、指纹折叠、低相似样本和失败样本清单。

指纹方法参考 Rogers & Hahn (2010)；数据来自 DeepChem 整理的 ESOL（Delaney 2004）。
这里使用 RDKit 的 Morgan 实现，不声称复现任何论文的软件或性能数字。
依赖见 code/ch06_exercises/requirements.txt。
"""
from pathlib import Path
import argparse
from collections import defaultdict
import hashlib
import io
import itertools
import json
import platform
import re

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import sklearn
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from rdkit import Chem, DataStructs, RDLogger, rdBase
from rdkit.Chem import AllChem, Descriptors, Draw, Lipinski, rdFingerprintGenerator, rdMolDescriptors
from rdkit.Chem.Scaffolds import MurckoScaffold

ROOT = Path(__file__).resolve().parents[1]
DATA_URL = 'https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/delaney-processed.csv'
ESOL_SHA256 = '8c06a76f0c6487d29ab0f903e6a7a7139f189ab3c1178f159c8be8964602f189'
TARGET = 'measured log solubility in mols per litre'

SEEDS = list(range(42, 72))          # 30 次重复划分；前 3 个与原教学包一致
DETAIL_SEEDS = (42, 43, 44)          # 只为这 3 次保存逐条预测，控制文件体积
HOLDOUT_GROUP_FRACTION = 0.2         # 留出 20% 的组，不是 20% 的行
LARGE_GROUP_SHARE = 0.05             # 占全部记录 5% 以上的骨架组记为“大组”
SIMILARITY_THRESHOLD = 0.3           # 演示用的低相似标记，未经校准
SIMILARITY_BINS = (0.0, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0001)

MORGAN = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=False)
CHIRAL = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=True)
DESCRIPTORS = {
    'MolWt': Descriptors.MolWt, 'LogP': Descriptors.MolLogP,
    'TPSA': rdMolDescriptors.CalcTPSA, 'HBD': Lipinski.NumHDonors,
    'HBA': Lipinski.NumHAcceptors, 'RotatableBonds': Lipinski.NumRotatableBonds,
    'RingCount': rdMolDescriptors.CalcNumRings,
    'AromaticAtoms': lambda m: sum(a.GetIsAromatic() for a in m.GetAtoms()),
}
MODEL_LABELS = {
    'mean': '训练集均值', 'descriptor_ridge': '描述符 + Ridge', 'descriptor_rf': '描述符 + 随机森林',
    'morgan_ridge': 'Morgan + Ridge', 'morgan_rf': 'Morgan + 随机森林',
}
SPLIT_LABELS = {'random': '按分子身份随机留出', 'scaffold': '按骨架留出'}
COLORS = {'blue': '#2a78d6', 'orange': '#eb6834', 'ink': '#0b0b0b', 'ink2': '#52514e',
          'muted': '#898781', 'grid': '#e1e0d9'}
FONT_STACK = "-apple-system, 'PingFang SC', 'Microsoft YaHei', 'Noto Sans CJK SC', sans-serif"


# ---------------------------------------------------------------- 表示与工具

def parse_molecule(smiles):
    mol = Chem.MolFromSmiles(str(smiles))
    if mol is None or mol.GetNumAtoms() == 0:
        raise ValueError(f'Invalid or empty SMILES: {smiles!r}')
    return mol


def path_fingerprint(mol, max_bonds=3):
    """至多 max_bonds 条键的简单路径集合，不哈希、不编码手性；原子重新编号不改变结果。"""
    def label(i):
        a = mol.GetAtomWithIdx(i)
        return f'{a.GetSymbol()}:{int(a.GetIsAromatic())}:{a.GetFormalCharge()}'

    features = set()

    def visit(path, tokens):
        features.add(min(tuple(tokens), tuple(reversed(tokens))))
        if len(path) - 1 == max_bonds:
            return
        for atom in mol.GetAtomWithIdx(path[-1]).GetNeighbors():
            j = atom.GetIdx()
            if j not in path:
                bond = str(mol.GetBondBetweenAtoms(path[-1], j).GetBondType())
                visit(path + [j], tokens + [bond, label(j)])

    for i in range(mol.GetNumAtoms()):
        visit([i], [label(i)])
    return features


def set_tanimoto(a, b):
    return len(a & b) / len(a | b) if a | b else 1.0


def scaffold_key(mol):
    """Bemis–Murcko 骨架；无环分子没有骨架，统一记为 ACYCLIC。"""
    return MurckoScaffold.MurckoScaffoldSmiles(mol=mol, includeChirality=False) or 'ACYCLIC'


def make_splits(identities, scaffolds, seed):
    """两种划分都按组留出 20% 的组；随机对照按分子身份分组，重复记录不跨边界。"""
    splitter = GroupShuffleSplit(n_splits=1, test_size=HOLDOUT_GROUP_FRACTION, random_state=seed)
    return {name: next(splitter.split(np.zeros(len(identities)), groups=groups))
            for name, groups in [('random', identities), ('scaffold', scaffolds)]}


def large_groups(groups, share=LARGE_GROUP_SHARE):
    """返回 {组名: 记录数}，只含占比不低于 share 的组。"""
    values, counts = np.unique(np.asarray(groups, dtype=str), return_counts=True)
    return {str(v): int(c) for v, c in zip(values, counts) if c / len(groups) >= share}


def nearest_training(fps, train, test):
    """测试分子到训练集的最大 Tanimoto 相似度；邻居只在训练集里找。"""
    train_fps = [fps[int(i)] for i in train]
    similarities, neighbors = [], []
    for i in test:
        values = DataStructs.BulkTanimotoSimilarity(fps[int(i)], train_fps)
        best = int(np.argmax(values))
        similarities.append(values[best])
        neighbors.append(int(train[best]))
    return np.array(similarities), np.array(neighbors)


def reflection_check(coordinates, center, neighbors):
    """镜像前后的原子间距离矩阵之差，以及手性中心处带符号体积的变化。

    带符号体积取中心原子指向三个邻居的向量的混合积；距离对镜像不变，体积变号。
    """
    coordinates = np.asarray(coordinates, dtype=float)
    mirrored = coordinates * np.array([1.0, 1.0, -1.0])

    def distances(points):
        return np.linalg.norm(points[:, None] - points[None, :], axis=-1)

    def volume(points):
        a, b, c = (points[j] - points[center] for j in neighbors)
        return float(np.dot(a, np.cross(b, c)))

    return (float(np.max(np.abs(distances(coordinates) - distances(mirrored)))),
            volume(coordinates), volume(mirrored))


def build_models(seed, jobs=2):
    """表示 × 回归器的 2×2 对照，加一个不看结构的均值基线。超参数事先固定，不用测试集调。"""
    def forest():
        return RandomForestRegressor(n_estimators=200, min_samples_leaf=2, max_features=0.7,
                                     random_state=seed, n_jobs=jobs)
    return [('mean', DummyRegressor(), 'descriptor'),
            ('descriptor_ridge', make_pipeline(StandardScaler(), Ridge(alpha=10.)), 'descriptor'),
            ('descriptor_rf', forest(), 'descriptor'),
            ('morgan_ridge', Ridge(alpha=10.), 'morgan'),
            ('morgan_rf', forest(), 'morgan')]


def rmse(observed, predicted):
    return float(np.sqrt(mean_squared_error(observed, predicted)))


def save_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def write_csv(frame, path, digits=None):
    """浮点数默认写 6 位有效数字，这样线程数不同造成的末位舍入差别不会进入文件；
    digits 给出时改为固定小数位，用来控制逐条记录文件的体积。"""
    frame.to_csv(path, index=False, encoding='utf-8-sig', lineterminator='\n',
                 float_format='%.6g' if digits is None else f'%.{digits}f')


# ---------------------------------------------------------------- 数据

def load_data(path):
    raw = pd.read_csv(path)
    required = {'smiles', 'Compound ID', TARGET}
    if not required.issubset(raw.columns):
        raise ValueError(f'Missing columns: {required - set(raw.columns)}')
    records, rejected, molecules = [], [], []
    for idx, row in raw.iterrows():
        try:
            mol = parse_molecule(row['smiles'])
            if len(Chem.GetMolFrags(mol)) != 1:
                raise ValueError('Multi-fragment structure excluded, not silently desalted')
            target = float(row[TARGET])
            if not np.isfinite(target):
                raise ValueError('Non-finite target')
            rec = {'source_row': int(idx), 'name': str(row['Compound ID']),
                   'smiles': Chem.MolToSmiles(mol, isomericSmiles=True),
                   'formula': rdMolDescriptors.CalcMolFormula(mol),
                   'scaffold': scaffold_key(mol), 'logS': target}
            rec.update({name: float(func(mol)) for name, func in DESCRIPTORS.items()})
            records.append(rec)
            molecules.append(mol)
        except (ValueError, RuntimeError) as exc:
            rejected.append({'source_row': int(idx), 'smiles': str(row['smiles']), 'reason': str(exc)})
    return raw, pd.DataFrame(records), molecules, pd.DataFrame(rejected, columns=['source_row', 'smiles', 'reason'])


# ---------------------------------------------------------------- 表示诊断

def representation_examples(frame, mols, fps, output):
    """异构体对、手性演示、指纹折叠、二维图与计算构象。"""
    pairs, paths = [], [path_fingerprint(m) for m in mols]
    for formula, group in frame.groupby('formula'):
        for a, b in itertools.combinations(group.drop_duplicates('smiles').index, 2):
            pairs.append({'formula': formula, 'name_a': frame.at[a, 'name'], 'name_b': frame.at[b, 'name'],
                          'row_a': int(a), 'row_b': int(b),
                          'MolWt_difference': abs(frame.at[a, 'MolWt'] - frame.at[b, 'MolWt']),
                          'path_tanimoto': set_tanimoto(paths[a], paths[b]),
                          'morgan_tanimoto': DataStructs.TanimotoSimilarity(fps[a], fps[b]),
                          'measured_logS_difference': abs(frame.at[a, 'logS'] - frame.at[b, 'logS'])})
    pair_frame = pd.DataFrame(pairs)
    write_csv(pair_frame, output / 'isomer_pairs.csv', digits=4)

    # 手性：指纹开关，以及镜像对距离矩阵和带符号体积的影响
    stereo = [parse_molecule(s) for s in ['C[C@H](O)C(=O)O', 'C[C@@H](O)C(=O)O']]
    with_h = Chem.AddHs(stereo[0])
    params = AllChem.ETKDGv3()
    params.randomSeed = 42
    AllChem.EmbedMolecule(with_h, params)
    center = Chem.FindMolChiralCenters(stereo[0])[0][0]      # 加氢不改变重原子编号
    heavy = sorted(n.GetIdx() for n in with_h.GetAtomWithIdx(center).GetNeighbors() if n.GetAtomicNum() > 1)
    max_diff, vol, vol_mirror = reflection_check(with_h.GetConformer().GetPositions(), center, heavy)
    save_json(output / 'stereochemistry_demo.json', {
        'source': 'controlled structural examples; no measured labels',
        'smiles': [Chem.MolToSmiles(m) for m in stereo],
        'morgan_similarity_without_chirality': DataStructs.TanimotoSimilarity(*[MORGAN.GetFingerprint(m) for m in stereo]),
        'morgan_similarity_with_chirality': DataStructs.TanimotoSimilarity(*[CHIRAL.GetFingerprint(m) for m in stereo]),
        'reflection_distance_matrix_max_abs_difference_A': max_diff,
        'signed_volume_original_A3': vol, 'signed_volume_mirrored_A3': vol_mirror})

    # 位折叠（同一分子的不同特征落到同一位）与整条指纹相同（不同结构得到同一向量）
    collisions, alias_summary = [], []
    for size in [64, 2048]:
        gen = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=size)
        signatures = defaultdict(list)
        sparse_sets = []
        for idx, mol in enumerate(mols):
            sparse = set(gen.GetSparseCountFingerprint(mol).GetNonzeroElements())
            sparse_sets.append(sparse)
            folded = gen.GetFingerprint(mol)
            collisions.append({'row_id': idx, 'fp_size': size, 'distinct_sparse_ids': len(sparse),
                               'occupied_bits': folded.GetNumOnBits(),
                               'folding_lost_ids': len(sparse) - len({int(i) % size for i in sparse})})
            signatures[folded.ToBitString()].append(idx)
        aliases = []
        for ids in signatures.values():
            for a, b in itertools.combinations(ids, 2):
                if frame.at[a, 'smiles'] != frame.at[b, 'smiles']:
                    aliases.append({'row_a': a, 'row_b': b, 'smiles_a': frame.at[a, 'smiles'],
                                    'smiles_b': frame.at[b, 'smiles'],
                                    'same_sparse_feature_set': sparse_sets[a] == sparse_sets[b]})
        alias_frame = pd.DataFrame(aliases, columns=['row_a', 'row_b', 'smiles_a', 'smiles_b', 'same_sparse_feature_set'])
        write_csv(alias_frame, output / f'fingerprint_aliases_{size}.csv')
        rows = [c for c in collisions if c['fp_size'] == size]
        alias_summary.append({'fp_size': size, 'records': len(rows),
                              'records_with_folding': sum(r['folding_lost_ids'] > 0 for r in rows),
                              'mean_lost_ids': float(np.mean([r['folding_lost_ids'] for r in rows])),
                              'identical_fingerprint_pairs': len(alias_frame),
                              'pairs_with_identical_sparse_set': int(alias_frame.same_sparse_feature_set.sum())})
    write_csv(pd.DataFrame(collisions), output / 'fingerprint_collisions.csv')
    write_csv(pd.DataFrame(alias_summary), output / 'fingerprint_summary.csv')

    # 二维图和计算构象：差异最大的一对异构体，加数据文件开头的 4 个分子
    selected = []
    if pairs:
        first = max(pairs, key=lambda p: p['measured_logS_difference'])
        selected = [first['row_a'], first['row_b']]
    selected = list(dict.fromkeys(selected + list(range(min(4, len(mols))))))
    graphs, conformer_rows = [], []
    sdf_stream = (output / 'calculated_conformers.sdf').open('w', encoding='utf-8', newline='\n')
    writer = Chem.SDWriter(sdf_stream)
    for idx in selected:
        mol = mols[idx]
        graphs.append({'row_id': idx, 'smiles': frame.at[idx, 'smiles'],
                       'atom_symbols': [a.GetSymbol() for a in mol.GetAtoms()],
                       'adjacency': Chem.GetAdjacencyMatrix(mol).tolist(),
                       'bonds': [[b.GetBeginAtomIdx(), b.GetEndAtomIdx(), str(b.GetBondType())] for b in mol.GetBonds()],
                       'path_features': [list(p) for p in sorted(paths[idx])]})
        m3 = Chem.AddHs(mol)
        params = AllChem.ETKDGv3()
        params.randomSeed = 42
        conformers = AllChem.EmbedMultipleConfs(m3, numConfs=3, params=params)
        for cid in conformers:
            status = AllChem.UFFOptimizeMolecule(m3, confId=int(cid), maxIters=300) if AllChem.UFFHasAllMoleculeParams(m3) else -1
            m3.SetProp('_Name', f'row_{idx}_conf_{cid}_calculated')
            writer.write(m3, confId=int(cid))
            coordinates = m3.GetConformer(int(cid)).GetPositions()
            distance = np.linalg.norm(coordinates[:, None] - coordinates[None, :], axis=-1)
            t = 0.7
            rotation = np.array([[np.cos(t), -np.sin(t), 0], [np.sin(t), np.cos(t), 0], [0, 0, 1]])
            moved = coordinates @ rotation.T + np.array([3., -2., 1.])
            moved_distance = np.linalg.norm(moved[:, None] - moved[None, :], axis=-1)
            conformer_rows.append({'row_id': idx, 'conformer_id': int(cid), 'UFF_status': status,
                                   'rotation_translation_distance_error': float(np.max(abs(distance - moved_distance))),
                                   'radius_of_gyration_A': float(rdMolDescriptors.CalcRadiusOfGyration(m3, confId=int(cid)))})
        if not len(conformers):
            conformer_rows.append({'row_id': idx, 'conformer_id': -1, 'UFF_status': 'embedding_failed'})
    writer.close()
    sdf_stream.close()
    save_json(output / 'graph_examples.json', graphs)
    write_csv(pd.DataFrame(conformer_rows), output / 'conformer_diagnostics.csv')
    return pair_frame, pd.DataFrame(alias_summary)


# ---------------------------------------------------------------- 评价

def evaluate(frame, fps, bits, seeds=SEEDS, detail_seeds=DETAIL_SEEDS, jobs=2, log=print):
    """对每个种子做随机与骨架两种划分，训练 5 个模型，返回指标、子集指标、预测和测试成员。"""
    features = {'descriptor': frame[list(DESCRIPTORS)].to_numpy(), 'morgan': bits}
    labels = frame.logS.to_numpy()
    identities, scaffolds = frame.smiles.to_numpy(), frame.scaffold.to_numpy()
    big = large_groups(scaffolds)
    acyclic = scaffolds == 'ACYCLIC'
    metrics, subsets, predictions, membership, domain = [], [], [], [], []
    for seed in seeds:
        for split, (train, test) in make_splits(identities, scaffolds, seed).items():
            assert not set(identities[train]) & set(identities[test])
            overlap = len(set(scaffolds[train]) & set(scaffolds[test]))
            if split == 'scaffold':
                assert overlap == 0
            max_sim, nearest = nearest_training(fps, train, test)
            test_groups = set(scaffolds[test])
            in_test = sorted(g for g in big if g in test_groups)
            membership.extend({'seed': seed, 'split': split, 'row_id': int(i)} for i in test)
            for name, model, kind in build_models(seed, jobs):
                x = features[kind]
                model.fit(x[train], labels[train])
                predicted = model.predict(x[test])
                error = np.abs(predicted - labels[test])
                metrics.append({'seed': seed, 'split': split, 'model': name, 'n_train': len(train),
                                'n_test': len(test), 'scaffold_overlap': overlap,
                                'RMSE': rmse(labels[test], predicted),
                                'MAE': float(mean_absolute_error(labels[test], predicted)),
                                'R2': float(r2_score(labels[test], predicted)),
                                'mean_train_similarity': float(np.mean(max_sim)),
                                'large_groups_in_test': ';'.join(in_test),
                                'n_test_acyclic': int(acyclic[test].sum())})
                for subset, mask in [('acyclic', acyclic[test]), ('ring', ~acyclic[test])]:
                    if mask.sum() >= 5:
                        subsets.append({'seed': seed, 'split': split, 'model': name, 'subset': subset,
                                        'n': int(mask.sum()), 'RMSE': rmse(labels[test][mask], predicted[mask]),
                                        'MAE': float(np.mean(error[mask]))})
                if name != 'mean':
                    domain.append(pd.DataFrame({'seed': seed, 'split': split, 'model': name,
                                                'max_train_tanimoto': max_sim, 'abs_error': error}))
                if seed in detail_seeds:
                    for pos, idx in enumerate(test):
                        predictions.append({'seed': seed, 'split': split, 'model': name, 'row_id': int(idx),
                                            'name': frame.at[idx, 'name'],
                                            'observed': float(labels[idx]), 'predicted': float(predicted[pos]),
                                            'residual': float(predicted[pos] - labels[idx]),
                                            'abs_error': float(error[pos]),
                                            'max_train_tanimoto': float(max_sim[pos]),
                                            'nearest_train_row': int(nearest[pos])})
            log(f'Finished seed={seed}, split={split}, train={len(train)}, test={len(test)}, '
                f'large groups in test={in_test or "none"}')
    return (pd.DataFrame(metrics), pd.DataFrame(subsets), pd.DataFrame(predictions),
            pd.DataFrame(membership), pd.concat(domain, ignore_index=True), big)


def summarize(metrics):
    """30 次重复的均值与样本标准差；骨架划分另按“大组是否进测试集”分层。"""
    overall = (metrics.groupby(['split', 'model'])
               .agg(n_repeats=('RMSE', 'size'), RMSE_mean=('RMSE', 'mean'), RMSE_std=('RMSE', 'std'),
                    MAE_mean=('MAE', 'mean'), MAE_std=('MAE', 'std'), R2_mean=('R2', 'mean'),
                    R2_std=('R2', 'std'), n_test_min=('n_test', 'min'), n_test_max=('n_test', 'max'))
               .reset_index())
    scaffold = metrics[metrics.split == 'scaffold'].copy()
    scaffold['large_group_in_test'] = scaffold.large_groups_in_test != ''
    stratified = (scaffold.groupby(['large_group_in_test', 'model'])
                  .agg(n_repeats=('RMSE', 'size'), RMSE_mean=('RMSE', 'mean'), RMSE_std=('RMSE', 'std'),
                       RMSE_min=('RMSE', 'min'), RMSE_max=('RMSE', 'max'),
                       n_test_min=('n_test', 'min'), n_test_max=('n_test', 'max'))
                  .reset_index())
    return overall, stratified


def paired_wins(metrics):
    """同一次划分里两个模型谁的 RMSE 更低；前两行改变表示，后两行改变回归器。"""
    comparisons = [('descriptor_ridge', 'morgan_ridge', '只换表示（Ridge）'),
                   ('descriptor_rf', 'morgan_rf', '只换表示（随机森林）'),
                   ('descriptor_ridge', 'descriptor_rf', '只换回归器（描述符）'),
                   ('morgan_ridge', 'morgan_rf', '只换回归器（Morgan）'),
                   ('descriptor_ridge', 'morgan_rf', '同时换表示和回归器（原教学包的对照）')]
    wide = metrics.pivot_table(index=['split', 'seed'], columns='model', values='RMSE')
    rows = []
    for split in ['random', 'scaffold']:
        table = wide.loc[split]
        for a, b, what in comparisons:
            diff = table[b] - table[a]
            rows.append({'split': split, 'comparison': what, 'model_a': a, 'model_b': b,
                         'n_repeats': len(diff), 'a_better': int((diff > 0).sum()),
                         'mean_RMSE_a': float(table[a].mean()), 'mean_RMSE_b': float(table[b].mean()),
                         'mean_difference_b_minus_a': float(diff.mean())})
    return pd.DataFrame(rows)


def domain_tables(domain):
    """到训练集的最近邻相似度与误差：分箱表，以及演示阈值两侧的 MAE。"""
    domain = domain.copy()
    labels = [f'{lo:.1f}–{min(hi, 1.0):.1f}' for lo, hi in zip(SIMILARITY_BINS[:-1], SIMILARITY_BINS[1:])]
    domain['similarity_bin'] = pd.cut(domain.max_train_tanimoto, SIMILARITY_BINS, right=False, labels=labels)
    bins = (domain.groupby(['split', 'model', 'similarity_bin'], observed=True)
            .agg(n=('abs_error', 'size'), MAE=('abs_error', 'mean'), median_abs_error=('abs_error', 'median'))
            .reset_index())
    domain['low_similarity'] = domain.max_train_tanimoto < SIMILARITY_THRESHOLD
    per_seed = (domain.groupby(['split', 'model', 'seed', 'low_similarity'])
                .agg(n=('abs_error', 'size'), MAE=('abs_error', 'mean')).reset_index())
    wide = per_seed.pivot_table(index=['split', 'model', 'seed'], columns='low_similarity', values='MAE')
    wide = wide.reindex(columns=[True, False]).rename(columns={True: 'low', False: 'other'}).dropna()
    threshold = (wide.assign(low_worse=wide['low'] > wide['other'])
                 .groupby(['split', 'model'])
                 .agg(seeds_with_both_groups=('low_worse', 'size'), seeds_low_similarity_worse=('low_worse', 'sum'),
                      mean_MAE_low=('low', 'mean'), mean_MAE_other=('other', 'mean')).reset_index())
    return bins, threshold


# ---------------------------------------------------------------- 图

def _use_cjk_font():
    wanted = ['PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', 'SimHei', 'Noto Sans CJK SC',
              'Source Han Sans SC', 'WenQuanYi Micro Hei', 'Arial Unicode MS']
    available = {f.name for f in font_manager.fontManager.ttflist}
    chosen = [name for name in wanted if name in available]
    plt.rcParams.update({'svg.fonttype': 'none', 'svg.hashsalt': 'ch06', 'axes.unicode_minus': False,
                         'font.family': 'sans-serif', 'font.sans-serif': chosen + ['DejaVu Sans'],
                         'font.size': 11, 'axes.edgecolor': COLORS['muted'], 'axes.labelcolor': COLORS['ink2'],
                         'xtick.color': COLORS['ink2'], 'ytick.color': COLORS['ink2'],
                         'axes.spines.top': False, 'axes.spines.right': False})


def save_svg(fig, path):
    """文字保留为可编辑的 text 元素，并把字体换成跨平台的字体栈。"""
    buffer = io.StringIO()
    fig.savefig(buffer, format='svg', metadata={'Date': None, 'Creator': 'code/ch06.py'})
    plt.close(fig)
    text = re.sub(r"(font: [^';\"]*?)'[^']+'", lambda m: m.group(1) + FONT_STACK, buffer.getvalue())
    text = re.sub(r'font-family: ?[^;"]+', 'font-family: ' + FONT_STACK, text)
    path.write_text(text, encoding='utf-8')


def plot_results(metrics, bins, failures, frame, mols, figures):
    _use_cjk_font()
    figures.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)
    models = ['descriptor_ridge', 'descriptor_rf', 'morgan_ridge', 'morgan_rf']
    short = ['描述符\nRidge', '描述符\n随机森林', 'Morgan\nRidge', 'Morgan\n随机森林']

    # 图 A：每次划分一个点；骨架划分里实心点表示有大骨架组进了测试集
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 4.3), sharey=True)
    baseline = metrics[metrics.model == 'mean'].groupby('split').RMSE.mean()
    for ax, split in zip(axes, ['random', 'scaffold']):
        part = metrics[metrics.split == split]
        for x, model in enumerate(models):
            rows = part[part.model == model]
            values = rows.RMSE.to_numpy()
            jitter = rng.uniform(-0.18, 0.18, len(rows))
            big = (rows.large_groups_in_test != '').to_numpy() & (split == 'scaffold')
            ax.scatter(x + jitter[~big], values[~big], s=26, facecolors='white', edgecolors=COLORS['blue'], linewidths=1.3, zorder=3)
            ax.scatter(x + jitter[big], values[big], s=26, color=COLORS['orange'], edgecolors='white', linewidths=0.6, zorder=4)
            ax.hlines(values.mean(), x - 0.3, x + 0.3, color=COLORS['ink'], linewidth=2, zorder=5)
            ax.text(x + 0.34, values.mean(), f'{values.mean():.2f}', ha='left', va='center', fontsize=9.5, color=COLORS['ink'])
        ax.axhline(baseline[split], color=COLORS['muted'], linestyle=(0, (4, 3)), linewidth=1)
        ax.text(len(models) - 0.35, baseline[split] + 0.025, '只预测训练集均值', ha='right', va='bottom', fontsize=9, color=COLORS['ink2'])
        ax.set_xticks(range(len(models)), short)
        ax.set_xlim(-0.6, len(models) - 0.3)
        ax.set_title(SPLIT_LABELS[split], fontsize=12, color=COLORS['ink'], loc='left')
        ax.grid(axis='y', color=COLORS['grid'], linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(axis='x', length=0)
    axes[0].set_ylabel('测试集 RMSE（logS 单位）')
    plotted = metrics[metrics.model.isin(models)].RMSE
    axes[0].set_ylim(min(0.6, plotted.min() - 0.1), max(plotted.max(), baseline.max()) + 0.2)
    handles = [plt.Line2D([], [], marker='o', linestyle='', markerfacecolor='white', markeredgecolor=COLORS['blue'], markeredgewidth=1.3, markersize=6, label='一次划分'),
               plt.Line2D([], [], marker='o', linestyle='', color=COLORS['orange'], markersize=6, label='一次划分，测试集含大骨架组（无环或苯环）'),
               plt.Line2D([], [], color=COLORS['ink'], linewidth=2, label='30 次划分的均值')]
    fig.legend(handles=handles, loc='lower center', ncol=3, frameon=False, fontsize=9.5)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    save_svg(fig, figures / 'fig-esol-splits.svg')

    # 图 B：骨架划分下，到训练集的最近邻相似度与误差
    fig, ax = plt.subplots(figsize=(7.4, 4.0))
    part = bins[bins.split == 'scaffold']
    for model, color, name in [('descriptor_ridge', COLORS['blue'], '描述符 + Ridge'), ('morgan_rf', COLORS['orange'], 'Morgan + 随机森林')]:
        rows = part[part.model == model]
        xs = np.arange(len(rows))
        ax.plot(xs, rows.MAE, color=color, linewidth=2, marker='o', markersize=7, markeredgecolor='white', markeredgewidth=1.5, label=name)
    rows = part[part.model == 'morgan_rf']
    ax.set_xticks(np.arange(len(rows)), [f'{b}\nn = {n}' for b, n in zip(rows.similarity_bin, rows.n)], fontsize=9.5)
    ax.set_xlim(-0.4, len(rows) - 0.6)
    ax.set_ylim(0, part.MAE.max() + 0.35)
    ax.legend(loc='upper right', frameon=False, fontsize=9.5)
    ax.set_xlabel('测试分子到训练集的最大 Tanimoto 相似度（Morgan，半径 2）')
    ax.set_ylabel('平均绝对误差（logS 单位）')
    ax.grid(axis='y', color=COLORS['grid'], linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    save_svg(fig, figures / 'fig-esol-domain.svg')

    # 图 C：失败样本结构（种子 42，骨架划分，Morgan + 随机森林，误差最大的 6 条）
    top = failures.head(6)
    # RDKit 的图例字体不含中文，这里用英文缩写：obs 实测，pred 预测，sim 到训练集的最大相似度
    legends = [f'{r.name}: obs {r.observed:.2f}, pred {r.predicted:.2f}, sim {r.max_train_tanimoto:.2f}'
               for r in top.itertuples()]
    svg = Draw.MolsToGridImage([mols[i] for i in top.row_id], molsPerRow=3, subImgSize=(300, 230),
                               legends=legends, useSVG=True)
    svg = svg if isinstance(svg, str) else svg.data
    svg = re.sub(r'font-family: ?[^;"]+', 'font-family: ' + FONT_STACK, svg)
    (figures / 'fig-esol-failures.svg').write_text(svg, encoding='utf-8')


# ---------------------------------------------------------------- 报告

def write_report(frame, overall, stratified, wins, threshold, alias_summary, pairs, provenance, big, output):
    def table(rows, header):
        lines = ['| ' + ' | '.join(header) + ' |', '|' + '|'.join(['---'] * len(header)) + '|']
        return '\n'.join(lines + ['| ' + ' | '.join(r) + ' |' for r in rows])

    order = ['mean', 'descriptor_ridge', 'descriptor_rf', 'morgan_ridge', 'morgan_rf']
    main = []
    for split in ['random', 'scaffold']:
        for model in order:
            r = overall[(overall.split == split) & (overall.model == model)].iloc[0]
            main.append([SPLIT_LABELS[split], MODEL_LABELS[model], f'{r.RMSE_mean:.3f} ± {r.RMSE_std:.3f}',
                         f'{r.MAE_mean:.3f} ± {r.MAE_std:.3f}', f'{r.R2_mean:.3f} ± {r.R2_std:.3f}',
                         f'{r.n_test_min}–{r.n_test_max}'])
    strat = []
    for flag in [False, True]:
        for model in order[1:]:
            found = stratified[(stratified.large_group_in_test == flag) & (stratified.model == model)]
            if found.empty:
                continue
            r = found.iloc[0]
            strat.append(['是' if flag else '否', MODEL_LABELS[model], str(r.n_repeats),
                          f'{r.RMSE_mean:.3f} ± {r.RMSE_std:.3f}', f'{r.RMSE_min:.3f}–{r.RMSE_max:.3f}',
                          f'{r.n_test_min}–{r.n_test_max}'])
    win_rows = [[SPLIT_LABELS[r.split], r.comparison, f'{MODEL_LABELS[r.model_a]} 对 {MODEL_LABELS[r.model_b]}',
                 f'{r.a_better} / {r.n_repeats}', f'{r.mean_RMSE_a:.3f} 对 {r.mean_RMSE_b:.3f}'] for r in wins.itertuples()]
    dom_rows = [[SPLIT_LABELS[r.split], MODEL_LABELS[r.model], f'{r.seeds_low_similarity_worse} / {r.seeds_with_both_groups}',
                 f'{r.mean_MAE_low:.3f}', f'{r.mean_MAE_other:.3f}']
                for r in threshold[threshold.model.isin(['descriptor_ridge', 'morgan_rf'])].itertuples()]
    fold_rows = [[str(r.fp_size), f'{r.records_with_folding} / {r.records}', f'{r.mean_lost_ids:.3f}',
                  str(r.identical_fingerprint_pairs), str(r.pairs_with_identical_sparse_set)] for r in alias_summary.itertuples()]
    p = pairs.sort_values('measured_logS_difference', ascending=False).iloc[0]
    big_text = '、'.join(f'{name}（{count} 条）' for name, count in sorted(big.items(), key=lambda kv: -kv[1]))
    text = f'''# 第6章代码实践：ESOL 实验结果

本页由 `code/ch06.py` 生成，数字与同目录的 CSV 一致。重新运行会覆盖本页。

## 数据

- 来源：[DeepChem 整理的 ESOL]({DATA_URL})，原始研究是 [Delaney (2004)](https://doi.org/10.1021/ci034243x)。目标列是 `{TARGET}`，即 log10(S / (mol·L⁻¹))。文件里已有的 ESOL 预测列没有用作特征或标签。
- 原始 {provenance['rows_raw']} 行，保留 {provenance['rows_used']} 行，排除 {provenance['rejected']} 行。按规范异构 SMILES 计有 {provenance['unique_identities']} 个不同分子，重复记录保留，但同一分子始终留在划分的同一侧。
- 骨架组 {provenance['unique_scaffolds']} 个。占全部记录 5% 以上的大组有：{big_text}。ACYCLIC 指全部无环分子，c1ccccc1 指只含一个苯环的分子。
- 文件没有逐条给出温度、pH、晶型和测量方法，所以这里不做条件外推，也不把残差解释成机理。
- 输入文件 SHA256：`{provenance['input_sha256']}`。

## 表示诊断

- 同分子式、不同结构的记录对共 {len(pairs)} 对。logS 差最大的一对是 {p.name_a} 与 {p.name_b}（{p.formula}）：分子量差 {p.MolWt_difference:.4f}，路径指纹相似度 {p.path_tanimoto:.3f}，Morgan 相似度 {p.morgan_tanimoto:.3f}，实测 logS 相差 {p.measured_logS_difference:.2f}。
- 乳酸对映体：不编码手性的 Morgan 指纹相似度是 1，打开手性编码后见 `stereochemistry_demo.json`。同一文件还记录了镜像前后原子间距离矩阵不变、带符号体积变号。
- 指纹折叠与整条指纹相同是两件事：

{table(fold_rows, ['位长', '发生位折叠的记录', '平均丢失的特征数', '整条指纹相同的结构对', '其中未折叠特征集合也相同'])}

  位长从 64 加到 2048 能消除折叠造成的混淆，消除不了未折叠时特征集合就相同的那些对。

## 划分与模型

- 两种划分都留出 20% 的**组**：随机对照按分子身份分组，骨架对照按 Bemis–Murcko 骨架分组。种子 {provenance['configuration']['seeds'][0]}–{provenance['configuration']['seeds'][-1]}，共 {len(provenance['configuration']['seeds'])} 次；同一种子下 5 个模型共用同一批训练和测试成员。
- 模型是“表示 × 回归器”的 2×2 对照，外加一个不看结构的均值基线。描述符是 8 个 RDKit 量（分子量、LogP、TPSA、氢键供体和受体数、可旋转键数、环数、芳香原子数）；Morgan 是半径 2、2048 位、不编码手性。Ridge 的 alpha = 10（描述符先在训练集上标准化）；随机森林 200 棵树、min_samples_leaf = 2、max_features = 0.7。超参数事先固定，没有用测试集调。
- 各次共享数据，等权汇总每次指标。样本标准差反映重分组和拟合随机性，不作置信区间。重复测量按行加权。

{table(main, ['划分', '模型', 'RMSE', 'MAE', 'R²', '测试集条数'])}

## 骨架划分要分层看

骨架划分的测试集条数随种子变化很大，取决于大骨架组有没有被抽进测试集。

{table(strat, ['测试集含大骨架组', '模型', '次数', 'RMSE', 'RMSE 范围', '测试集条数'])}

## 表示和回归器分别起了多大作用

{table(win_rows, ['划分', '比较', '模型', '前者 RMSE 更低的次数', '平均 RMSE'])}

## 相似度与误差

低相似指测试分子到训练集的最大 Tanimoto 相似度小于 {SIMILARITY_THRESHOLD}。这个阈值只作演示，没有校准。

{table(dom_rows, ['划分', '模型', '低相似组误差更大的次数', '低相似组 MAE', '其余 MAE'])}

上表按次等权。图中分箱合并所有测试行次，结果见 `domain_bins.csv`。

## 文件

下表列出本地重跑会生成的文件。公开版仅含汇总、配置和运行记录，逐行文件须本地生成。

| 文件 | 内容 |
|---|---|
| `molecules.csv` | 规范 SMILES、分子式、骨架、8 个描述符和实测 logS；`row_id` 指这张表的零起始行号 |
| `metrics.csv`、`metrics_summary.csv` | 每次划分每个模型的指标；各次的均值和标准差 |
| `scaffold_stratified_summary.csv`、`subset_metrics.csv` | 按大组是否进测试集分层；无环和含环测试分子各自的误差 |
| `paired_wins.csv` | 同一次划分里两两比较 |
| `predictions.csv`、`failure_samples.csv` | 种子 42–44 的逐条预测；种子 42 骨架划分里 Morgan + 随机森林误差最大的 12 条 |
| `test_membership.csv` | 每次划分的测试成员，其余记录都在训练集 |
| `domain_bins.csv`、`domain_threshold.csv` | 相似度分箱误差；阈值两侧的比较 |
| `isomer_pairs.csv`、`fingerprint_collisions.csv`、`fingerprint_summary.csv`、`fingerprint_aliases_*.csv` | 异构体对和两类指纹混淆 |
| `stereochemistry_demo.json`、`graph_examples.json`、`calculated_conformers.sdf`、`conformer_diagnostics.csv` | 手性演示、示例二维图、计算构象及其刚体不变性检查 |
| `duplicate_identities.csv`、`rejected_rows.csv` | 重复记录和被排除的记录 |
| `provenance.json`、`run_log.txt` | 数据哈希、软件版本、参数和运行日志 |

构象由 ETKDG 生成、UFF 优化，是计算结果，不是实验结构，也没有用于训练。
'''
    (output / 'README.md').write_text(text, encoding='utf-8')


# ---------------------------------------------------------------- 主流程

def run(data_path, output, figures=None, seeds=SEEDS, jobs=2):
    RDLogger.DisableLog('rdApp.*')
    output.mkdir(parents=True, exist_ok=True)
    log_lines = []

    def log(message):
        print(message, flush=True)
        log_lines.append(message)

    raw, frame, mols, rejected = load_data(data_path)
    if len(frame) < 20:
        raise ValueError('Too few valid measured molecules')
    write_csv(frame, output / 'molecules.csv')
    write_csv(rejected, output / 'rejected_rows.csv')
    write_csv(frame[frame.duplicated('smiles', keep=False)], output / 'duplicate_identities.csv')
    fps = [MORGAN.GetFingerprint(m) for m in mols]
    bits = np.array([np.asarray(fp) for fp in fps], dtype=np.float32)
    pairs, alias_summary = representation_examples(frame, mols, fps, output)
    log(f'Loaded {len(frame)} rows, {frame.smiles.nunique()} identities, {frame.scaffold.nunique()} scaffold groups')

    metrics, subsets, predictions, membership, domain, big = evaluate(frame, fps, bits, seeds, DETAIL_SEEDS, jobs, log)
    overall, stratified = summarize(metrics)
    wins = paired_wins(metrics)
    bins, threshold = domain_tables(domain)
    failures = (predictions[(predictions.seed == DETAIL_SEEDS[0]) & (predictions.model == 'morgan_rf')
                            & (predictions.split == 'scaffold')].nlargest(12, 'abs_error'))
    for name, table in [('metrics', metrics), ('metrics_summary', overall), ('scaffold_stratified_summary', stratified),
                        ('subset_metrics', subsets), ('paired_wins', wins), ('predictions', predictions),
                        ('test_membership', membership), ('domain_bins', bins), ('domain_threshold', threshold),
                        ('failure_samples', failures)]:
        write_csv(table, output / f'{name}.csv', digits=4 if name == 'predictions' else None)

    input_sha256 = hashlib.sha256(data_path.read_bytes()).hexdigest()
    is_reference = input_sha256 == ESOL_SHA256
    provenance = {'data_url': DATA_URL if is_reference else None, 'input_file': data_path.name,
                  'input_sha256': input_sha256, 'is_reference_esol': is_reference,
                  'rows_raw': len(raw), 'rows_used': len(frame), 'rejected': len(rejected),
                  'unique_identities': int(frame.smiles.nunique()), 'unique_scaffolds': int(frame.scaffold.nunique()),
                  'acyclic_rows': int((frame.scaffold == 'ACYCLIC').sum()), 'large_scaffold_groups': big,
                  'method_reference': 'https://doi.org/10.1021/ci100050t',
                  'data_reference': 'https://doi.org/10.1021/ci034243x' if is_reference else None,
                  'versions': {'python': platform.python_version(), 'rdkit': rdBase.rdkitVersion,
                               'numpy': np.__version__, 'pandas': pd.__version__, 'sklearn': sklearn.__version__,
                               'matplotlib': matplotlib.__version__},
                  'configuration': {'seeds': list(seeds), 'detail_seeds': list(DETAIL_SEEDS),
                                    'holdout_group_fraction': HOLDOUT_GROUP_FRACTION,
                                    'large_group_share': LARGE_GROUP_SHARE, 'Morgan_radius': 2, 'Morgan_bits': 2048,
                                    'includeChirality': False, 'ridge_alpha': 10, 'rf_trees': 200,
                                    'rf_min_samples_leaf': 2, 'rf_max_features': 0.7,
                                    'similarity_threshold': SIMILARITY_THRESHOLD}}
    save_json(output / 'provenance.json', provenance)
    write_report(frame, overall, stratified, wins, threshold, alias_summary, pairs, provenance, big, output)
    if figures is not None:
        plot_results(metrics, bins, failures, frame, mols, figures)
    log(overall.round(3).to_string(index=False))
    try:
        shown = output.resolve().relative_to(ROOT)
    except ValueError:                      # 输出目录在仓库之外时只记目录名，不写本机路径
        shown = output.name
    log(f'Results: {shown}')
    (output / 'run_log.txt').write_text('\n'.join(log_lines) + '\n', encoding='utf-8')
    return overall


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--data', type=Path, default=ROOT / 'data' / 'ch06' / 'delaney-processed.csv')
    parser.add_argument('--output', type=Path, default=ROOT / 'resources' / 'annual' / '2026-2027' / 'results' / 'ch06' / 'esol')
    parser.add_argument('--figures', type=Path, default=ROOT / 'assets' / 'ch06', help='图的输出目录；传 none 则不画图')
    parser.add_argument('--repeats', type=int, default=len(SEEDS), help='重复划分次数，默认 30')
    parser.add_argument('--jobs', type=int, default=2, help='随机森林使用的线程数，不影响结果')
    args = parser.parse_args()
    if not args.data.is_file():
        parser.error(f'Dataset missing: {args.data}. See code/ch06_exercises/README.md.')
    figures = None if str(args.figures).lower() == 'none' else args.figures
    run(args.data, args.output, figures, SEEDS[:args.repeats], args.jobs)


if __name__ == '__main__':
    main()
