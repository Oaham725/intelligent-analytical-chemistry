"""把已算好的结果导出给第6章的分节互动模块。

从仓库根目录运行（先跑完 code/ch06.py 和 01_small_cases.py；02_cmrt_chirality.py 是选做）：
    python code/ch06_exercises/export_lab_data.py

浏览器里不训练模型，互动模块只读这里写出的 assets/js/ch06-lab-data.js。
文件里只有汇总数字和几个教学用小分子，不含 ESOL 或 CMRT 的逐条记录。
"""
from pathlib import Path
import csv
import json

from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import AllChem, rdFingerprintGenerator

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / 'resources' / 'annual' / '2026-2027' / 'results' / 'ch06'
TARGET = ROOT / 'assets' / 'js' / 'ch06-lab-data.js'
RDLogger.DisableLog('rdApp.*')


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def fingerprint_table():
    """每对分子在 半径 × 位型/计数型 × 是否含立体 下的 Tanimoto 相似度。"""
    pairs = [
        ('alkanes', '癸烷 与 十二烷', 'CCCCCCCCCC', 'CCCCCCCCCCCC', '沸点 174.1 和 216.3 °C'),
        ('alkene', '顺- 与 反-1,2-二氯乙烯', 'Cl/C=C\\Cl', 'Cl/C=C/Cl', '沸点 60.1 和 47.6 °C'),
        ('butanol', '(R)- 与 (S)-2-丁醇', 'CC[C@@H](C)O', 'CC[C@H](C)O', '沸点相同；在适当手性环境中可能保留不同'),
        ('sulfoxide', '甲基苯基亚砜的一对镜像', 'C[S@](=O)c1ccccc1', 'C[S@@](=O)c1ccccc1', '手性中心是硫'),
        ('rings', '十氢萘 与 联环戊烷', 'C1CCC2CCCCC2C1', 'C1CCC(C1)C1CCCC1', '都是 C₁₀H₁₈，环系不同'),
    ]
    table = []
    for key, name, a, b, note in pairs:
        ma, mb = Chem.MolFromSmiles(a), Chem.MolFromSmiles(b)
        values = {}
        for radius in (1, 2, 3):
            for chirality in (False, True):
                gen = rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=2048, includeChirality=chirality)
                bit = DataStructs.TanimotoSimilarity(gen.GetFingerprint(ma), gen.GetFingerprint(mb))
                count = DataStructs.TanimotoSimilarity(gen.GetCountFingerprint(ma), gen.GetCountFingerprint(mb))
                values[f'r{radius}-{"stereo" if chirality else "plain"}-bit'] = round(bit, 3)
                values[f'r{radius}-{"stereo" if chirality else "plain"}-count'] = round(count, 3)
        table.append({'id': key, 'name': name, 'smiles': [a, b], 'note': note, 'tanimoto': values})
    return table


def graph(smiles, name):
    """重原子图：二维坐标和邻接表，供浏览器里的颜色细化使用。"""
    mol = Chem.MolFromSmiles(smiles)
    AllChem.Compute2DCoords(mol)
    conf = mol.GetConformer()
    xs = [conf.GetAtomPosition(i).x for i in range(mol.GetNumAtoms())]
    ys = [conf.GetAtomPosition(i).y for i in range(mol.GetNumAtoms())]
    span = max(max(xs) - min(xs), max(ys) - min(ys)) or 1.0
    nodes = [{'x': round((x - min(xs)) / span, 3), 'y': round((y - min(ys)) / span, 3)} for x, y in zip(xs, ys)]
    edges = [[b.GetBeginAtomIdx(), b.GetEndAtomIdx()] for b in mol.GetBonds()]
    return {'name': name, 'smiles': smiles, 'nodes': nodes, 'edges': edges}


def esol():
    metrics = read_csv(RESULTS / 'esol' / 'metrics.csv')
    out = {}
    for row in metrics:
        slot = out.setdefault(row['split'], {}).setdefault(row['model'], {'rmse': [], 'large': [], 'n_test': []})
        slot['rmse'].append(round(float(row['RMSE']), 3))
        slot['large'].append(1 if row['large_groups_in_test'] else 0)
        slot['n_test'].append(int(row['n_test']))
    bins = [{'split': r['split'], 'model': r['model'], 'bin': r['similarity_bin'], 'n': int(r['n']), 'mae': round(float(r['MAE']), 3)}
            for r in read_csv(RESULTS / 'esol' / 'domain_bins.csv')
            if r['model'] in ('descriptor_ridge', 'morgan_rf') and r['split'] == 'scaffold']
    return {'repeats': out, 'domain_bins': bins}


def cmrt():
    path = RESULTS / 'cmrt' / 'summary.csv'
    if not all((path.parent / n).exists() for n in ['summary.csv','audit.json','columns.json']):
        return None
    rows = [{'column': r['column'], 'split': r['split'], 'model': r['model'],
             'r2': round(float(r['R2_mean']), 3), 'r2_sd': round(float(r['R2_std']), 3),
             'order': None if r['split']=='row' else round(float(r['order_mean']), 3),
             'order_sd': None if r['split']=='row' else round(float(r['order_std']), 3)}
            for r in read_csv(path)]
    audit = json.loads((RESULTS / 'cmrt' / 'audit.json').read_text(encoding='utf-8'))
    cols = json.loads((path.parent / 'columns.json').read_text(encoding='utf-8'))
    need = {(sp, model) for sp in ('row','molecule','scaffold','literature')
            for model in ('conditions','descriptors','morgan_chiral','morgan_plain')}
    if not need.issubset({(r['split'],r['model']) for r in rows if r['column']=='ADH'}):
        return None
    return {'summary': rows, 'column': cols['ADH'],
            'consistency': audit['elution_order_across_literature']['by_column']['ADH']}


def main():
    small = json.loads((RESULTS / 'small_cases.json').read_text(encoding='utf-8'))
    data = {
        'isomers': small['isomer_panel']['molecules'],
        'hammett': small['hammett']['points'],
        'fingerprints': fingerprint_table(),
        'graphs': [graph('C1CCC2CCCCC2C1', '十氢萘'), graph('C1CCC(C1)C1CCCC1', '联环戊烷')],
        'mirror': {'distance_difference': small['mirror_geometry']['distance_matrix_max_abs_difference_A'],
                   'volume': round(small['mirror_geometry']['signed_volume_A3'], 2),
                   'volume_mirrored': round(small['mirror_geometry']['signed_volume_mirrored_A3'], 2)},
        'esol': esol(),
        'cmrt': cmrt(),
    }
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    text = ('/* 由 code/ch06_exercises/export_lab_data.py 生成，请勿手改。只含汇总结果和教学用小分子。 */\n'
            'window.CH06_LAB_DATA = ' + json.dumps(data, allow_nan=False, ensure_ascii=False, separators=(',', ':')) + ';\n')
    TARGET.write_text(text, encoding='utf-8')
    print('已写入', TARGET.relative_to(ROOT), f'{len(text) / 1024:.1f} KB')


if __name__ == '__main__':
    main()
