"""第6章小例子：每个例子检验一种表示保留了什么、丢了什么。

从仓库根目录运行：
    python code/ch06_exercises/01_small_cases.py

正文 6.2–6.6 的主要教学对照在这里计算，结果写入
resources/annual/2026-2027/results/ch06/small_cases.json。
每组例子都带 assert；RDKit 版本变化导致现象改变时，脚本会直接报错。
沸点取自 PubChem 和 NIST WebBook，pKa 取自 PubChem，σ 取自 Hansch、Leo、Taft (1991) 的汇编。
"""
from pathlib import Path
import csv
import json
import math

import numpy as np
from rdkit import Chem, DataStructs, RDLogger, rdBase
from rdkit.Chem import AllChem, Crippen, Descriptors, MACCSkeys, rdFingerprintGenerator, rdMolDescriptors

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data' / 'ch06'
OUTPUT = ROOT / 'resources' / 'annual' / '2026-2027' / 'results' / 'ch06'
FIGURES = ROOT / 'assets' / 'ch06'
RDLogger.DisableLog('rdApp.*')


def morgan(radius=2, size=2048, chirality=False, redundant=False):
    return rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=size, includeChirality=chirality,
                                                      includeRedundantEnvironments=redundant)


def tanimoto(a, b, radius=2, size=2048, chirality=False, counts=False, redundant=False):
    gen = morgan(radius, size, chirality, redundant)
    if counts:
        return DataStructs.TanimotoSimilarity(gen.GetCountFingerprint(a), gen.GetCountFingerprint(b))
    return DataStructs.TanimotoSimilarity(gen.GetFingerprint(a), gen.GetFingerprint(b))


def read_panel():
    with (DATA / 'isomer_panel.csv').open(encoding='utf-8', newline='') as handle:
        return list(csv.DictReader(handle))


# ---------------------------------------------------------------- 1. C4H10O 异构体

def isomer_panel(rows):
    """8 个 C4H10O 异构体：每种表示能分出几个不同的值。"""
    rows = [r for r in rows if r['set'] == 'C4H10O']
    mols = [Chem.MolFromSmiles(r['smiles']) for r in rows]
    for row, mol in zip(rows, mols):                       # 名称里的 R/S 要和 SMILES 一致
        centers = Chem.FindMolChiralCenters(mol, useLegacyImplementation=False)
        if row['name_zh'].startswith('('):
            assert centers and centers[0][1] == row['name_zh'][1], (row['name_zh'], centers)
    representations = {
        '分子式': lambda m: rdMolDescriptors.CalcMolFormula(m),
        '分子量 + 氢键供体数 + 氢键受体数 + TPSA': lambda m: (round(Descriptors.MolWt(m), 3), rdMolDescriptors.CalcNumHBD(m),
                                                 rdMolDescriptors.CalcNumHBA(m), round(rdMolDescriptors.CalcTPSA(m), 2)),
        '再加 Crippen logP': lambda m: (rdMolDescriptors.CalcNumHBD(m), round(rdMolDescriptors.CalcTPSA(m), 2),
                                     round(Crippen.MolLogP(m), 3)),
        'MACCS 键': lambda m: MACCSkeys.GenMACCSKeys(m).ToBitString(),
        'Morgan（半径 2，不含手性）': lambda m: morgan().GetFingerprint(m).ToBitString(),
        'Morgan（半径 2，含手性）': lambda m: morgan(chirality=True).GetFingerprint(m).ToBitString(),
        '规范 SMILES（去掉立体）': lambda m: Chem.MolToSmiles(m, isomericSmiles=False),
        '规范 SMILES（保留立体）': lambda m: Chem.MolToSmiles(m),
    }
    distinct = {}
    for name, func in representations.items():
        groups = {}
        for row, mol in zip(rows, mols):
            groups.setdefault(func(mol), []).append(row['name_zh'])
        distinct[name] = {'distinct_values': len(groups),
                          'merged_groups': [g for g in groups.values() if len(g) > 1]}
    table = [{'name': r['name_zh'], 'smiles': Chem.MolToSmiles(m), 'boiling_point_C': float(r['boiling_point_C']),
              'MolWt': round(Descriptors.MolWt(m), 2), 'HBD': rdMolDescriptors.CalcNumHBD(m),
              'HBA': rdMolDescriptors.CalcNumHBA(m), 'TPSA': round(rdMolDescriptors.CalcTPSA(m), 2),
              'CrippenLogP': round(Crippen.MolLogP(m), 3)} for r, m in zip(rows, mols)]
    assert distinct['分子式']['distinct_values'] == 1
    assert distinct['分子量 + 氢键供体数 + 氢键受体数 + TPSA']['distinct_values'] == 2      # 只分出醇和醚
    assert distinct['Morgan（半径 2，不含手性）']['distinct_values'] == 7                # 对映体被合并
    assert distinct['Morgan（半径 2，含手性）']['distinct_values'] == 8
    assert distinct['规范 SMILES（保留立体）']['distinct_values'] == 8
    return {'molecules': table, 'distinct_by_representation': distinct}


# ---------------------------------------------------------------- 2. 立体与计数

def stereo_and_counts(rows):
    by_name = {r['name_zh']: Chem.MolFromSmiles(r['smiles']) for r in rows}
    r_ol, s_ol = by_name['(R)-2-丁醇'], by_name['(S)-2-丁醇']
    cis, trans = by_name['顺-1,2-二氯乙烯'], by_name['反-1,2-二氯乙烯']
    decane, dodecane = by_name['癸烷'], by_name['十二烷']
    result = {
        'butan-2-ol_enantiomers': {'morgan_without_chirality': tanimoto(r_ol, s_ol),
                                   'morgan_with_chirality': tanimoto(r_ol, s_ol, chirality=True)},
        'dichloroethene_cis_trans': {
            'same_MolWt_TPSA_logP': bool(Descriptors.MolWt(cis) == Descriptors.MolWt(trans)
                                         and rdMolDescriptors.CalcTPSA(cis) == rdMolDescriptors.CalcTPSA(trans)
                                         and Crippen.MolLogP(cis) == Crippen.MolLogP(trans)),
            'morgan_without_stereo': tanimoto(cis, trans),
            'morgan_with_stereo': tanimoto(cis, trans, chirality=True)},
        'decane_dodecane': {f'radius_{r}': {'bit': tanimoto(decane, dodecane, radius=r),
                                            'count': tanimoto(decane, dodecane, radius=r, counts=True)}
                            for r in (1, 2, 3, 4)},
    }
    assert result['butan-2-ol_enantiomers']['morgan_without_chirality'] == 1.0
    assert result['butan-2-ol_enantiomers']['morgan_with_chirality'] < 1.0
    assert result['dichloroethene_cis_trans']['same_MolWt_TPSA_logP']
    assert result['dichloroethene_cis_trans']['morgan_without_stereo'] == 1.0
    assert result['dichloroethene_cis_trans']['morgan_with_stereo'] < 1.0
    alkanes = result['decane_dodecane']
    for radius in (1, 2, 3):
        pair = alkanes[f'radius_{radius}']
        assert pair['bit'] == 1.0 and pair['count'] < 1.0
    assert math.isclose(alkanes['radius_4']['bit'], 13 / 14, rel_tol=1e-12)
    return result


# ---------------------------------------------------------------- 3. 手性在指纹里何时可见

def chirality_visibility():
    """含手性的 Morgan 指纹在不同半径下能否区分镜像分子。"""
    pairs = {
        '2-丁醇': ('CC[C@@H](C)O', 'CC[C@H](C)O'),
        '乳酸': ('C[C@H](O)C(=O)O', 'C[C@@H](O)C(=O)O'),
        '1-溴-2,2-二芳基乙烷型（手性碳带两个芳环）': ('BrC[C@H](c1ccccc1)c1cc(-c2ccccc2)cc(-c2ccccc2)c1',
                                        'BrC[C@@H](c1ccccc1)c1cc(-c2ccccc2)cc(-c2ccccc2)c1'),
        '甲基苯基亚砜（手性硫）': ('C[S@](=O)c1ccccc1', 'C[S@@](=O)c1ccccc1'),
        '乙基甲基苯基氧化膦（手性磷）': ('CC[P@](C)(=O)c1ccccc1', 'CC[P@@](C)(=O)c1ccccc1'),
    }
    out = {}
    for name, (a, b) in pairs.items():
        ma, mb = Chem.MolFromSmiles(a), Chem.MolFromSmiles(b)
        assert Chem.MolToSmiles(ma) != Chem.MolToSmiles(mb), name            # 立体 SMILES 始终能区分
        assert Chem.MolToSmiles(ma, isomericSmiles=False) == Chem.MolToSmiles(mb, isomericSmiles=False)
        out[name] = {'smiles': [a, b],
                     'tanimoto_with_chirality': {f'radius_{r}': tanimoto(ma, mb, radius=r, chirality=True)
                                                 for r in (1, 2, 3, 5)}}
    # 同一镜像对，固定半径和手性选项，只改变硫氧键的输入写法。
    sulfoxide = out['甲基苯基亚砜（手性硫）']
    assert all(t == 1.0 for t in sulfoxide['tanimoto_with_chirality'].values())
    charged = ['C[S@+]([O-])c1ccccc1', 'C[S@@+]([O-])c1ccccc1']
    score = tanimoto(*map(Chem.MolFromSmiles, charged), radius=2, chirality=True)
    assert math.isclose(score, 13 / 19, rel_tol=1e-12)
    sulfoxide['charge_separated'] = {'smiles': charged, 'radius_2_with_chirality': score}
    return out


# ---------------------------------------------------------------- 4. 指纹折叠

def folding():
    mol = Chem.MolFromSmiles('CC(C)Cc1ccc(cc1)C(C)C(=O)O')                   # 布洛芬
    distinct = len(morgan().GetSparseCountFingerprint(mol).GetNonzeroElements())
    bits = {str(size): morgan(size=size).GetFingerprint(mol).GetNumOnBits() for size in (64, 128, 256, 512, 1024, 2048)}
    assert bits['64'] < distinct                                             # 位长越短，丢得越多
    assert bits['64'] <= bits['2048'] <= distinct
    return {'molecule': '布洛芬', 'distinct_environments_radius_2': distinct, 'on_bits_by_length': bits}


# ---------------------------------------------------------------- 5. 1-WL 分不开的一对

def wl_histograms(smiles, rounds):
    """颜色细化：初始颜色是元素，每轮把自己的颜色和邻居颜色的多重集合并成新颜色。"""
    mol = Chem.MolFromSmiles(smiles)
    colors = {a.GetIdx(): a.GetSymbol() for a in mol.GetAtoms()}
    history = [sorted(colors.values())]  # 第 0 轮只比较元素初始色
    for _ in range(rounds):
        colors = {a.GetIdx(): '(%s|%s)' % (colors[a.GetIdx()],
                                           ','.join(sorted(colors[n.GetIdx()] for n in a.GetNeighbors())))
                  for a in mol.GetAtoms()}
        history.append(sorted(colors.values()))
    return history


def wl_pair():
    decalin, bicyclopentyl = 'C1CCC2CCCCC2C1', 'C1CCC(C1)C1CCCC1'
    a, b = Chem.MolFromSmiles(decalin), Chem.MolFromSmiles(bicyclopentyl)
    left, right = wl_histograms(decalin, 6), wl_histograms(bicyclopentyl, 6)
    assert left[0] == right[0] == ['C'] * 10
    same = [x == y for x, y in zip(left[1:], right[1:], strict=True)]
    by_radius = {f'radius_{r}': {'bit': tanimoto(a, b, radius=r), 'count': tanimoto(a, b, radius=r, counts=True)}
                 for r in (1, 2, 3, 4)}
    assert rdMolDescriptors.CalcMolFormula(a) == rdMolDescriptors.CalcMolFormula(b) == 'C10H18'
    with_redundancy = tanimoto(a, b, radius=3, counts=True, redundant=True)
    assert by_radius['radius_3']['count'] == 0.875
    assert with_redundancy == 1.0
    assert len(same) == 6 and all(same)                                                         # 6 轮颜色直方图始终相同
    assert Chem.MolToSmiles(a) != Chem.MolToSmiles(b)                        # 但它们是不同的分子
    return {'molecules': {'十氢萘': decalin, '联环戊烷': bicyclopentyl}, 'formula': 'C10H18',
            'wl_round_0': {'十氢萘': left[0], '联环戊烷': right[0]},
            'radius_3_count_with_redundant_environments': with_redundancy,
            'wl_histograms_identical_per_round': same, 'morgan_tanimoto': by_radius}


# ---------------------------------------------------------------- 6. 镜像与距离矩阵

def mirror_geometry():
    mol = Chem.AddHs(Chem.MolFromSmiles('CC[C@@H](C)O'))
    params = AllChem.ETKDGv3()
    params.randomSeed = 7
    AllChem.EmbedMolecule(mol, params)
    xyz = mol.GetConformer().GetPositions()
    mirrored = xyz * np.array([1.0, 1.0, -1.0])
    center = Chem.FindMolChiralCenters(mol, useLegacyImplementation=False)[0][0]
    heavy = sorted(n.GetIdx() for n in mol.GetAtomWithIdx(center).GetNeighbors() if n.GetAtomicNum() > 1)

    def distances(points):
        return np.linalg.norm(points[:, None] - points[None, :], axis=-1)

    def volume(points):
        u, v, w = (points[j] - points[center] for j in heavy)
        return float(np.dot(u, np.cross(v, w)))

    diff = float(np.max(np.abs(distances(xyz) - distances(mirrored))))
    assert diff < 1e-9 and volume(xyz) * volume(mirrored) < 0
    return {'molecule': '(R)-2-丁醇', 'distance_matrix_max_abs_difference_A': diff,
            'signed_volume_A3': volume(xyz), 'signed_volume_mirrored_A3': volume(mirrored)}


# ---------------------------------------------------------------- 7. 玻尔兹曼权重

def boltzmann():
    gas_constant = 1.987204e-3                                               # kcal/(mol·K)
    return {'temperature_K': 298.15,
            'population_ratio_per_kcal': {f'{dg:.1f}': math.exp(dg / (gas_constant * 298.15)) for dg in (0.5, 1.0, 2.0)}}


# ---------------------------------------------------------------- 8. Hammett：取代苯酚的 pKa

def linear_fit(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    slope, intercept = np.polyfit(x, y, 1)
    r2 = 1 - np.sum((y - intercept - slope * x) ** 2) / np.sum((y - y.mean()) ** 2)
    return {'rho': float(slope), 'intercept': float(intercept), 'R2': float(r2)}


def hammett():
    with (DATA / 'phenol_pka.csv').open(encoding='utf-8', newline='') as handle:
        rows = list(csv.DictReader(handle))
    pka0 = next(float(r['pKa']) for r in rows if r['substituent'] == 'H')
    y = [pka0 - float(r['pKa']) for r in rows]                               # log(K/K0) = pKa(H) − pKa(X)
    sigma = np.array([float(r['sigma']) for r in rows])
    minus = np.array([float(r['sigma_minus']) for r in rows])
    with_sigma = linear_fit(sigma, y)
    with_sigma_minus = linear_fit(minus, y)
    # 理论相对式固定 b=0，仅作对照。图 6-2 仍使用自由截距。
    through_origin = {'all_sigma': float((sigma @ y) / (sigma @ sigma)),
                      'p_nitro_uses_sigma_minus': float((minus @ y) / (minus @ minus))}
    assert math.isclose(through_origin['all_sigma'], 2.765720, abs_tol=5e-7)
    assert math.isclose(through_origin['p_nitro_uses_sigma_minus'], 2.191216, abs_tol=5e-7)
    keep = [i for i, r in enumerate(rows) if not (r['substituent'] == 'NO2' and r['position'] == 'para')]
    without_p_nitro = linear_fit([float(rows[i]['sigma']) for i in keep], [y[i] for i in keep])
    assert with_sigma_minus['R2'] > with_sigma['R2']                         # 对位硝基换用 σ⁻ 后更接近直线
    return {'n_points': len(rows), 'all_sigma': with_sigma, 'p_nitro_uses_sigma_minus': with_sigma_minus,
            'through_origin_rho': through_origin, 'without_p_nitro': without_p_nitro,
            'points': [{'label': (r['position'][:1] + '-' if r['position'] else '') + r['substituent'],
                        'pKa': float(r['pKa']), 'sigma': float(r['sigma']), 'sigma_minus': float(r['sigma_minus'])}
                       for r in rows]}


def plot_hammett(result):
    """取代苯酚的 Hammett 图：全部用 σ 的直线，以及对位硝基改用 σ⁻ 后的位置。"""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import matplotlib.pyplot as plt
    from ch06 import COLORS, _use_cjk_font, save_svg
    _use_cjk_font()
    # Allow fallback for the superscript minus in σ⁻.
    plt.rcParams['font.family'] = [plt.rcParams['font.sans-serif'][0], 'DejaVu Sans']
    points = result['points']
    pka0 = next(p['pKa'] for p in points if p['label'] == 'H')
    fig, ax = plt.subplots(figsize=(8.8, 4.9))
    xs = np.linspace(-0.4, 1.4, 50)
    offsets = {'p-OCH3': (0, 9, 'center'), 'p-CH3': (-6, -16, 'right'), 'm-CH3': (4, -17, 'left'), 'H': (7, 6, 'left'),
               'p-NO2': (-6, -17, 'right')}        # 左下角几个点靠得近，标签逐个错开
    for key, color, style, label in [('all_sigma', COLORS['muted'], (0, (4, 3)), '全部用 σ 拟合'),
                                     ('p_nitro_uses_sigma_minus', COLORS['blue'], 'solid', '对位硝基用 σ⁻')]:
        fit = result[key]
        ax.plot(xs, fit['intercept'] + fit['rho'] * xs, color=color, linestyle=style, linewidth=2,
                label=f"{label}：ρ = {fit['rho']:.3f}，b = {fit['intercept']:.3f}，R² = {fit['R2']:.3f}")
    for p in points:
        y = pka0 - p['pKa']
        ax.scatter(p['sigma'], y, s=52, color=COLORS['ink'], edgecolors='white', linewidths=1.2, zorder=3)
        dx, dy, ha = offsets.get(p['label'], (8, -14, 'left'))
        ax.annotate(p['label'].replace('CH3', 'CH₃').replace('NO2', 'NO₂'), (p['sigma'], y),
                    xytext=(dx, dy), textcoords='offset points', ha=ha, fontsize=9.5, color=COLORS['ink'])
        if p['sigma_minus'] != p['sigma']:
            ax.scatter(p['sigma_minus'], y, s=60, facecolors='white', edgecolors=COLORS['orange'], linewidths=2, zorder=3)
            ax.annotate('', (p['sigma_minus'] - 0.03, y), (p['sigma'] + 0.03, y),
                        arrowprops={'arrowstyle': '->', 'color': COLORS['orange'], 'linewidth': 1.5})
            ax.annotate('同一个点，横坐标换成 σ⁻', (p['sigma_minus'], y), xytext=(4, -20), textcoords='offset points',
                        ha='center', fontsize=9.5, color=COLORS['ink'])
    ax.set_xlabel('取代基常数 σ（对位硝基的空心点用 σ⁻）')
    ax.set_ylabel('log(K/K₀) = pKa(苯酚) − pKa(取代苯酚)')
    ax.set_xlim(-0.42, 1.45)
    ax.grid(color=COLORS['grid'], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=9.5, loc='upper left')
    fig.tight_layout()
    FIGURES.mkdir(parents=True, exist_ok=True)
    save_svg(fig, FIGURES / 'fig-hammett.svg')


def main():
    rows = read_panel()
    results = {'rdkit_version': rdBase.rdkitVersion,
               'isomer_panel': isomer_panel(rows), 'stereo_and_counts': stereo_and_counts(rows),
               'chirality_visibility': chirality_visibility(), 'folding': folding(), 'wl_pair': wl_pair(),
               'mirror_geometry': mirror_geometry(), 'boltzmann': boltzmann(), 'hammett': hammett()}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / 'small_cases.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')

    panel = results['isomer_panel']['distinct_by_representation']
    print('C4H10O 的 8 个异构体，各表示给出的不同取值数：')
    for name, info in panel.items():
        print(f"  {name}: {info['distinct_values']} / 8")
    sc = results['stereo_and_counts']
    print('2-丁醇对映体 Morgan 相似度：不含手性 %.2f，含手性 %.2f' % (
        sc['butan-2-ol_enantiomers']['morgan_without_chirality'], sc['butan-2-ol_enantiomers']['morgan_with_chirality']))
    print('顺/反-1,2-二氯乙烯 Morgan 相似度：不含立体 %.2f，含立体 %.2f' % (
        sc['dichloroethene_cis_trans']['morgan_without_stereo'], sc['dichloroethene_cis_trans']['morgan_with_stereo']))
    print('癸烷与十二烷：', {k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in sc['decane_dodecane'].items()})
    print('含手性 Morgan 对镜像分子的相似度（1.00 表示看不见手性）：')
    for name, info in results['chirality_visibility'].items():
        print(f"  {name}: " + ', '.join(f"r={k[-1]} {v:.2f}" for k, v in info['tanimoto_with_chirality'].items()))
    print('电荷分离式亚砜，半径 2 含手性 T：',
          results['chirality_visibility']['甲基苯基亚砜（手性硫）']['charge_separated']['radius_2_with_chirality'])
    print('布洛芬：', results['folding'])
    print('十氢萘与联环戊烷：6 轮 WL 直方图是否相同', results['wl_pair']['wl_histograms_identical_per_round'])
    print('  Morgan：', {k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in results['wl_pair']['morgan_tanimoto'].items()})
    print('半径 3 保留冗余环境的计数 T：', results['wl_pair']['radius_3_count_with_redundant_environments'])
    print('镜像：', results['mirror_geometry'])
    print('298.15 K 下每差 1 kcal/mol 的布居比：%.2f' % results['boltzmann']['population_ratio_per_kcal']['1.0'])
    h = results['hammett']
    print('强制过原点斜率：', h['through_origin_rho'])
    print('取代苯酚 pKa：全部用 σ，ρ = %.2f，R² = %.3f；对位硝基用 σ⁻，ρ = %.2f，R² = %.3f' % (
        h['all_sigma']['rho'], h['all_sigma']['R2'], h['p_nitro_uses_sigma_minus']['rho'], h['p_nitro_uses_sigma_minus']['R2']))
    print('已写入', (OUTPUT / 'small_cases.json').relative_to(ROOT))
    plot_hammett(h)
    print('已写入', (FIGURES / 'fig-hammett.svg').relative_to(ROOT))


if __name__ == '__main__':
    main()
