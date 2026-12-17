"""Predict EI spectra of C8H10 from other structures. Python >=3.10, stdlib only.
See README.md for the design, selection.csv for attribution and data hashes.
"""
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / 'results'
# Query order follows the chapter. Each pair contains two real records.
PAIRS = [('JP000961', 'JP001672'), ('JP000207', 'JP001533'),
         ('JP000208', 'JP001534'), ('JP000209', 'JP001535')]
NAMES = ['乙苯', '邻二甲苯', '间二甲苯', '对二甲苯']
MODES = ['mean', 'atom_mix', 'graph_abs', 'graph_loss', 'graph_mix', 'other_record']
TOL = 1e-10


def normalized(v):
    norm = math.sqrt(math.fsum(x*x for x in v.values()))
    if not norm:
        raise ValueError("empty vector")
    return {k: x/norm for k, x in v.items()}


def dot(a, b):
    return math.fsum(v*b.get(k, 0) for k, v in a.items())


def blend(spectra, weights):
    out = defaultdict(float)
    for y, w in zip(spectra, weights, strict=True):
        for k, value in y.items():
            out[k] += w*value
    return dict(out)


def load():
    data = {}
    with (HERE/'selection.csv').open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            if row['role'] == 'exclude':
                continue
            name = row['accession'] + '.txt'
            file = HERE/'raw'/name
            if not file.exists():
                file = HERE.parent/'data/raw'/name
            if hashlib.sha256(file.read_bytes()).hexdigest() != row['sha256']:
                raise ValueError('hash mismatch: '+name)
            raw = file.read_text(encoding='utf8')
            def field(key):
                return next(line[len(key):].strip() for line in raw.splitlines()
                            if line.startswith(key))
            if not (field('ACCESSION:') == row['accession'] and
                    field('AC$MASS_SPECTROMETRY: IONIZATION_ENERGY ') == '70 eV' and
                    field('AC$MASS_SPECTROMETRY: ION_MODE ') == 'POSITIVE' and
                    field('AC$INSTRUMENT_TYPE:') == 'EI-B' and
                    field('CH$FORMULA:') == row['formula'] and
                    field('CH$LINK: INCHIKEY ')[:14] == row['connectivity']):
                raise ValueError('record metadata mismatch: '+name)
            c, h = map(int, re.fullmatch(r'C(\d+)H(\d+)', row['formula']).groups())
            smi = field('CH$SMILES:')
            assert h == 2*c-6 and c == smi.lower().count('c')
            peaks = defaultdict(float)
            lines = raw.split('PK$PEAK:')[1].split('//')[0].splitlines()[1:]
            assert len(lines) == int(field('PK$NUM_PEAK:'))
            for line in lines:
                mz, val, _ = map(float, line.split())
                # Exact keys on the half-unit grid, including the 0.5 peaks.
                if not (mz > 0 and (2*mz).is_integer() and 0 <= val < math.inf):
                    raise ValueError('unsupported grid or intensity')
                peaks[mz] += val
            key = row['accession'].split('-')[-1]
            if key in data:
                raise ValueError('duplicate accession')
            data[key] = dict(row, smiles=smi, mass=12*c+h, spectrum=normalized(peaks))
    return data


def features(smiles, depth=1):
    """Only C, aromatic c, branches and a single ring numbered 1 are supported."""
    if not re.fullmatch(r'[cC()1]+', smiles) or smiles.count('1') != 2 or smiles.count('c') != 6:
        raise ValueError('outside the teaching subset')
    atoms, adj, stack = [], [], []
    prev = ring = None
    def connect(i, j):
        adj[i].append(j)
        adj[j].append(i)
    for token in smiles:
        if token in 'cC':
            i = len(atoms)
            atoms.append(token)
            adj.append([])
            if prev is not None:
                connect(prev, i)
            prev = i
        elif token == '(':
            stack.append(prev)
        elif token == ')':
            prev = stack.pop()
        elif ring is None:
            ring = prev
        else:
            connect(ring, prev)
    assert not stack and all(sum(atoms[j]=='c' for j in adj[i]) == 2
                             for i, a in enumerate(atoms) if a == 'c')
    labels = [(atom, len(adj[i])) for i, atom in enumerate(atoms)]
    counts = Counter(labels)
    if depth == 1:
        counts.update((label, tuple(sorted(labels[j] for j in adj[i])))
                      for i, label in enumerate(labels))
    elif depth != 0:
        raise ValueError('choose depth 0 or 1')
    return normalized(counts)


def solve(matrix, b):
    """Cholesky solve, positive definite because the ridge penalty is positive."""
    n = len(b)
    l = [[0.0]*n for _ in b]
    z, x = [0.0]*n, [0.0]*n
    for i in range(n):
        for j in range(i+1):
            v = matrix[i][j] - sum(l[i][k]*l[j][k] for k in range(j))
            l[i][j] = math.sqrt(v) if i == j else v/l[j][j]
        z[i] = (b[i]-sum(l[i][k]*z[k] for k in range(i)))/l[i][i]
    for i in reversed(range(n)):
        x[i] = (z[i]-sum(l[k][i]*x[k] for k in range(i+1,n)))/l[i][i]
    return x


def fit(train, depth, penalty):
    if penalty <= 0:
        raise ValueError('positive ridge penalty required')
    groups = defaultdict(list)
    for r in train:
        if r['formula'] == 'C8H10' or r['role'] != 'train':
            raise ValueError('target leakage')
        groups[r['connectivity']].append(r)
    x, direct, loss = [], [], []
    for _, group in sorted(groups.items()):
        assert len({r['smiles'] for r in group}) == 1
        x.append(features(group[0]['smiles'], depth))
        avg = blend([r['spectrum'] for r in group], [1/len(group)]*len(group))
        direct.append(avg)
        loss.append({group[0]['mass']-mz:i for mz,i in avg.items()})
    gram = [[dot(a,b)+penalty*(i==j) for j,b in enumerate(x)] for i,a in enumerate(x)]

    def predict(smiles, mass, mode):
        # No query spectrum, accession, instrument, or RI is an input here.
        if mode == 'mean':
            a = blend(direct, [1/len(x)]*len(x))
            return normalized({k:v for k,v in a.items() if k <= mass+2})
        t = features(smiles, depth)
        weights = solve(gram, [dot(t, v) for v in x])
        a = blend(direct, weights)
        b = {mass-d:i for d,i in blend(loss, weights).items()}
        mix = {'abs': 1, 'loss': 0, 'mix': .5}[mode]
        raw = blend([a,b], [mix, 1-mix])
        return normalized({k:v for k,v in raw.items() if 0 < k <= mass+2 and v>0})
    return predict


def winners(scores):
    return [j for j,s in enumerate(scores) if max(scores)-s <= TOL]


def evaluate(data, penalty=.1):
    train = [r for r in data.values() if r['role']=='train']
    assert {k for k,r in data.items() if r['role']=='test'} == {k for p in PAIRS for k in p}
    assert all(data[a]['connectivity']==data[b]['connectivity'] for a,b in PAIRS)
    assert len({data[a]['connectivity'] for a,b in PAIRS}) == 4
    assert len(train)==39 and len({r['connectivity'] for r in train})==20
    graph, atom = fit(train,1,penalty), fit(train,0,penalty)
    preds, rows, metrics = {}, [], []
    for mode in MODES:
        if mode != 'other_record':
            preds[mode] = [(atom if mode=='atom_mix' else graph)(
                data[a]['smiles'], data[a]['mass'], mode.split('_')[-1]) for a,b in PAIRS]
        scores_true = []
        correct = tied = 0
        for i,pair in enumerate(PAIRS):
            for side, query in enumerate(pair):
                library = ([data[p[1-side]]['spectrum'] for p in PAIRS]
                           if mode=='other_record' else preds[mode])
                scores = [dot(data[query]['spectrum'], v) for v in library]
                best = winners(scores)
                correct += best == [i]
                tied += len(best)>1
                scores_true.append(scores[i])
                rows.append([mode,query,NAMES[i],*scores,'/'.join(NAMES[j] for j in best),
                             scores[i]-max(s for j,s in enumerate(scores) if j!=i),int(best==[i])])
        metrics.append([mode,math.fsum(scores_true)/len(scores_true),correct,tied,8-correct-tied])
    return metrics,rows,preds


def save(name, header, rows):
    with (OUT/name).open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(header)
        for row in rows:
            writer.writerow([f'{v:.10f}' if isinstance(v,float) else v for v in row])


def plot(rows):
    """Use a single [0,1] scale; dot = column maximum in that row, outline = label."""
    s = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1230 824" width="1230" height="824">',
         '<title>四种异构体的预测谱检索</title>',
         '<desc>每行同一实测查询，左列模型三种二甲苯始终同分，右列模型唯一命中一条。</desc>',
         '<rect width="1230" height="824" fill="white"/>',
         '<g font-family="Microsoft YaHei, PingFang SC, Arial, sans-serif">']
    def label(x,y,t,size=19,anchor='start',color='#193148',weight=400):
        s.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}">{t}</text>')
    label(32,48,'同一张实测谱，哪一个结构排在第一？',32,weight=700)
    label(32,88,'每格为余弦相似度，颜色越深越接近 1。橙框标示记录中的结构，圆点标示本行最高分（含并列）。',21)
    label(32,188,'实测查询',20,weight=700)
    for pane,mode in enumerate(['atom_mix','graph_mix']):
        x=235+pane*493
        label(x,144,['A    只统计碳原子类型','B    加入一轮邻居信息'][pane],24,weight=700)
        subset=[r for r in rows if r[0]==mode]
        for j,t in enumerate(NAMES):
            label(x+57+j*116,188,t,18,'middle')
        for i,r in enumerate(subset):
            y=208+i*58+(i//2)*9
            if pane==0:
                label(32,y+34,r[1],19)
                label(140,y+34,r[2],17,color='#425a70')
            scores=r[3:7]
            for j,v in enumerate(scores):
                left=x+116*j
                shade='#'+''.join(f'{round(a+(b-a)*v):02x}' for a,b in zip((245,249,251),(9,75,97)))
                ink='#fff' if v>.59 else '#102c41'
                s.append(f'<rect x="{left}" y="{y}" width="111" height="53" rx="3" fill="{shade}"/>')
                if NAMES[j]==r[2]:
                    s.append(f'<rect x="{left+2}" y="{y+2}" width="107" height="49" rx="2" fill="none" stroke="#f78c31" stroke-width="4"/>')
                if j in winners(scores):
                    s.append(f'<circle cx="{left+15}" cy="{y+26}" r="4.5" fill="{ink}"/>')
                label(left+60,y+34,f'{v:.3f}',21,'middle',ink,600)
        tied=sum('/' in row[7] for row in subset)
        label(x,741,f'唯一命中 {sum(row[-1] for row in subset)}/8    最高分并列 {tied}/8',21,weight=700)
    label(32,792,'MassBank 2025.05.1   /   Fac_Eng_Univ_Tokyo   /   EI 70 eV   /   CC BY-NC-SA   /   记录与作者见 selection.csv',17,color='#43596a')
    s.append('</g></svg>')
    (OUT/'isomer_rank.svg').write_text('\n'.join(s),encoding='utf8')


def channel_check(data):
    a,b = [data[k]['spectrum'] for k in PAIRS[1]]
    def mask(y):
        return normalized({k:v for k,v in y.items() if k not in (90,91)})
    return [dot(a,b),dot(mask(a),mask(b))]


def main():
    OUT.mkdir(exist_ok=True)
    data = load()
    metrics,rows,preds = evaluate(data)
    plot(rows)
    template = (HERE/'lab.template.html').read_text(encoding='utf8')
    (OUT/'lab.html').write_text(template.replace('__ROWS__', json.dumps(rows, ensure_ascii=False)),
                                encoding='utf8')
    save('channel_check.csv',['pair','full_cosine','masked_90_91_posthoc'],
         [['JP000207 vs JP001533',*channel_check(data)]])
    header = ['model','mean_true_cosine','unique_correct','tied_top','unique_wrong']
    save('metrics.csv',header,metrics)
    save('ranking.csv',['model','query','truth',*NAMES,'first','true_minus_best_other','unique_correct'],rows)
    save('predicted_peaks.csv',['model','candidate','mz','intensity_L2'],
         ([mode,NAMES[i],mz,y[mz]] for mode,spectra in preds.items()
          for i,y in enumerate(spectra) for mz in sorted(y)))
    save('sensitivity.csv',['lambda',*header],
         ([lam,*r] for lam in [.01,.1,1.] for r in evaluate(data,lam)[0]))
    for row in metrics:
        print(row)
    return rows


if __name__ == '__main__':
    main()
