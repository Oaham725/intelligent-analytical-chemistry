#!/usr/bin/env python3
"""Chapter 10 reproducible EI-library/retention teaching case (Python 3.10+).

Only the four original MassBank reference spectra are experimental public data.
All query spectra, reference RI values, retention times and calibration signals
are explicitly simulated. Scores are teaching rules, never probabilities.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import html
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent / 'ch10_exercises'
DATA = ROOT / 'data'
RESULTS = ROOT / 'results'
RULES = dict(mz_tolerance_da=0.3, minimum_cosine=0.8, ri_window=20.0,
             cosine_weight=0.5, ri_weight=0.5, ambiguity_gap=0.03)
RECORDS = [
    ('ethylbenzene', '乙苯', 'JP000961', 860.0),
    ('o-xylene', '邻二甲苯', 'JP000207', 900.0),
    ('m-xylene', '间二甲苯', 'JP000208', 880.0),
    ('p-xylene', '对二甲苯', 'JP000209', 878.0),
]

def parse_massbank(path: Path) -> dict:
    """Read original intensities (second column), keep source metadata."""
    metadata = {}; peaks = []; in_peaks = False
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith('PK$PEAK:'):
            in_peaks = True
        elif in_peaks and line.startswith('  '):
            parts = line.split()
            peaks.append([float(parts[0]), float(parts[1])])
        elif ': ' in line and not in_peaks:
            key, value = line.split(': ', 1)
            metadata.setdefault(key, []).append(value)
    if len(peaks) != int(metadata['PK$NUM_PEAK'][0]):
        raise ValueError(f'Peak count mismatch: {path.name}')
    return {'metadata': metadata, 'peaks': clean_peaks(peaks)}

def clean_peaks(peaks):
    """Reject nonfinite/negative values; merge exact duplicate m/z; drop zeros."""
    out = {}
    for mz, intensity in peaks:
        mz, intensity = float(mz), float(intensity)
        if not math.isfinite(mz) or not math.isfinite(intensity) or mz <= 0 or intensity < 0:
            raise ValueError('m/z must be positive; intensities finite and nonnegative')
        if intensity:
            out[mz] = out.get(mz, 0.0) + intensity
    return sorted(out.items())

def cosine_sparse(query, library, tolerance=0.3):
    """One-to-one sparse peak matching, without integer-bin rounding.

    Edges satisfying abs(mz_q-mz_r)<=tolerance are sorted by smallest mass
    difference, then largest intensity product, then index. Greedy matching is
    explicit and deterministic. Whole-spectrum norms include unmatched peaks.
    This simple matching is suitable for these separated nominal EI peaks; it
    is not a globally optimal assignment for dense high-resolution spectra.
    If either norm is zero, mathematical cosine is undefined; the returned
    0.0 is only a program sentinel and the decision layer rejects no signal.
    """
    q, r = clean_peaks(query), clean_peaks(library)
    qnorm = math.sqrt(sum(i*i for _, i in q)); rnorm = math.sqrt(sum(i*i for _, i in r))
    if not qnorm or not rnorm:
        return 0.0, []
    edges = sorted((abs(qm-rm), -qi*ri, a, b)
                   for a,(qm,qi) in enumerate(q) for b,(rm,ri) in enumerate(r)
                   if abs(qm-rm) <= tolerance + 1e-12)
    used_q = set(); used_r = set(); pairs = []; dot = 0.0
    for delta, _, a, b in edges:
        if a not in used_q and b not in used_r:
            used_q.add(a); used_r.add(b); dot += q[a][1]*r[b][1]
            pairs.append({'query_mz': q[a][0], 'reference_mz': r[b][0], 'mass_error_da': delta})
    return min(1.0, max(0.0, dot/(qnorm*rnorm))), pairs

def fit_rt_alignment(observed, reference):
    """Least-squares map t_reference = a*t_observed+b, using internal standards."""
    if len(observed) != len(reference) or len(reference) < 2:
        raise ValueError('At least two paired internal standards are required')
    xm = sum(observed)/len(observed); ym = sum(reference)/len(reference)
    denom = sum((x-xm)**2 for x in observed)
    if denom == 0:
        raise ValueError('Internal standards must span different times')
    a = sum((x-xm)*(y-ym) for x,y in zip(observed,reference))/denom
    return a, ym-a*xm

def apply_rt(t, a, b): return a*t+b

def linear_ri(t, alkane_n=8, t_n=6.0, t_next=10.0):
    """Programmed-temperature linear RI, not the logarithmic isothermal Kovats RI."""
    if not t_n <= t <= t_next or t_next <= t_n:
        raise ValueError('RI interpolation requires valid bracketing alkane standards')
    return 100*(alkane_n+(t-t_n)/(t_next-t_n))

def candidate_matrix(query, references, rules=None):
    rules = RULES if rules is None else rules
    rows = []
    for ref in references:
        cos, pairs = cosine_sparse(query['peaks'], ref['peaks'], rules['mz_tolerance_da'])
        delta = None if query['ri'] is None or ref['ri'] is None else abs(query['ri']-ref['ri'])
        ri_score = None if delta is None else max(0.0, 1.0-delta/rules['ri_window'])
        fused = None if ri_score is None else rules['cosine_weight']*cos+rules['ri_weight']*ri_score
        eligible = bool(cos >= rules['minimum_cosine'] and delta is not None and delta <= rules['ri_window'])
        rows.append(dict(candidate=ref['id'], name_zh=ref['name_zh'], cosine=cos,
                         matched_peak_count=len(pairs),
                         cosine_defined=bool(clean_peaks(query['peaks']) and clean_peaks(ref['peaks'])),
                         reference_ri=ref['ri'],
                         query_ri=query['ri'], delta_ri=delta, ri_score=ri_score,
                         fused_score=fused, eligible=eligible))
    return sorted(rows, key=lambda x: (-x['cosine'], x['candidate']))

def decide(query, references, rules=None):
    rules = RULES if rules is None else rules
    rows = candidate_matrix(query, references, rules)
    baseline = rows[0]['candidate'] if rows else None  # forced Top-1 baseline
    qualified = sorted([r for r in rows if r['eligible']],
                       key=lambda r: (-r['fused_score'], r['candidate']))
    if not rows:
        status, selection, reason = 'reject_empty_library', None, '参考库为空：不能给出候选'
    elif not clean_peaks(query['peaks']):
        status, selection, reason = 'reject_no_signal', None, '零谱：无有效信号'
    elif rows[0]['cosine'] < rules['minimum_cosine']:
        status, selection, reason = 'reject_low_similarity', None, '最高余弦低于教学阈值'
    elif query['ri'] is None:
        status, selection, reason = 'candidate_only_missing_ri', None, '缺少RI：只报告谱图候选'
    elif any(r['cosine'] >= rules['minimum_cosine'] and r['reference_ri'] is None for r in rows):
        status, selection, reason = 'candidate_only_missing_ri', None, '高相似候选缺参考RI：无法排除未覆盖候选'
    elif not qualified:
        status, selection, reason = 'reject_ri_conflict', None, '可用谱图候选均与RI窗口冲突'
    elif len(qualified)>1 and qualified[0]['fused_score']-qualified[1]['fused_score'] < rules['ambiguity_gap']:
        status, selection, reason = 'ambiguous', None, f'前两位融合分差小于{rules["ambiguity_gap"]:g}：保留异构体歧义'
    else:
        status, selection, reason = 'tentative_candidate', qualified[0]['candidate'], '规则支持暂定候选；仍需同条件标准品等确认'
    return dict(query_id=query['id'], baseline_forced_top1=baseline,
                baseline_top3=[r['candidate'] for r in rows[:3]],
                fused_order=[r['candidate'] for r in qualified], status=status,
                selected=selection, reason_zh=reason, evidence=rows,
                source_label=query['source_label'], data_origin=query['data_origin'])

def load_references():
    references = []
    for ident, name, record, ri in RECORDS:
        source = DATA/'raw'/f'MSBNK-Fac_Eng_Univ_Tokyo-{record}.txt'
        parsed = parse_massbank(source)
        references.append(dict(id=ident, name_zh=name, accession=parsed['metadata']['ACCESSION'][0],
                               peaks=parsed['peaks'], ri=ri, ri_origin='teaching simulation; not a measured/library RI'))
    return references

def write_csv(path, rows, fieldnames=None):
    rows = list(rows)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames or list(rows[0]))
        writer.writeheader(); writer.writerows(rows)

def write_json(path, data): path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def build_teaching_queries(refs):
    byid = {r['id']: r for r in refs}
    def perturb(ident, factors=None, shift=0.04):
        # Explicitly designed stress case, never an independent test spectrum.
        return [[mz+shift, intensity*(factors or {}).get(mz, 1)] for mz,intensity in byid[ident]['peaks']]
    specs = [
      ('Q1_clean_o', 'o-xylene', perturb('o-xylene'), 900.0, '公开邻二甲苯谱平移+0.04 Da；RI900为模拟'),
      ('Q2_attenuated_p', 'p-xylene', perturb('p-xylene', {105.0:0.75,106.0:0.85}), 878.0, '公开对二甲苯谱m/z105和106分别乘0.75和0.85；加0.04 Da；RI878模拟'),
      ('Q3_isomer_ambiguity', 'p-xylene', perturb('p-xylene'), 879.0, '公开对二甲苯谱平移+0.04 Da；RI879模拟；特意处于间/对RI中间'),
      ('Q4_missing_ri', 'p-xylene', perturb('p-xylene'), None, '公开对二甲苯谱平移+0.04 Da；RI故意缺失'),
      ('Q5_ri_conflict', 'o-xylene', perturb('o-xylene'), 1040.0, '公开邻二甲苯谱平移+0.04 Da；RI1040为故意冲突的模拟值'),
      ('Q6_outside_library', 'outside_library', [[149.03,100],[163.02,70],[177.04,40],[191.01,20]], 950.0, '完全手工构造的无重叠峰向量；不对应任何指定真实化合物'),
      ('Q7_zero', None, [], 878.0, '完全手工构造零谱，用于拒识边界检查'),
    ]
    out = []
    for ident, label, peaks, ri, origin in specs:
        out.append(dict(id=ident, source_label=label, peaks=peaks, ri=ri,
                        data_origin='teaching simulation: '+origin))
    return out

def rt_case():
    reference = [4.,8.,12.,16.]
    error = [.005,-.004,.003,-.004]
    observed = [1.025*t+.18+e for t,e in zip(reference,error)]
    a,b = fit_rt_alignment(observed,reference)
    anchors = [dict(standard=f'IS{i+1}',reference_min=r,observed_min=o,
                    corrected_min=apply_rt(o,a,b),before_residual_min=o-r,
                    after_residual_min=apply_rt(o,a,b)-r)
               for i,(r,o) in enumerate(zip(reference,observed))]
    hold_ref = [5.,9.,14.]
    hold_obs = [1.025*t+.18+e for t,e in zip(hold_ref,[.002,-.003,.004])]
    hold = [dict(standard=f'CHECK{i+1}',reference_min=r,observed_min=o,
                 corrected_min=apply_rt(o,a,b),before_residual_min=o-r,
                 after_residual_min=apply_rt(o,a,b)-r)
            for i,(r,o) in enumerate(zip(hold_ref,hold_obs))]
    rmse = lambda rows,key: math.sqrt(sum(r[key]**2 for r in rows)/len(rows))
    return dict(origin='所有RT、内标、检查点均为教学模拟。检查点未用于拟合，但来自同一人工漂移模型；不构成外部验证。',
                generating_model='observed_min = 1.025 * reference_min + 0.18 + specified error',
                correction_model=dict(a=a,b=b,equation='reference_hat = a * observed + b'),
                calibration=anchors, holdout_simulated_checkpoints=hold,
                anchor_rmse_before_min=rmse(anchors,'before_residual_min'),
                anchor_rmse_after_min=rmse(anchors,'after_residual_min'),
                check_rmse_before_min=rmse(hold,'before_residual_min'),
                check_rmse_after_min=rmse(hold,'after_residual_min'),
                linear_ri_example=dict(origin='独立教学示例，不是上述查询的实测RI',
                    n=8,t_n_min=6,t_next_min=10,t_unknown_min=9.12,
                    ri=linear_ri(9.12)))

def source_manifest():
    out=[]
    for ident,name,record,_ in RECORDS:
        f=DATA/'raw'/f'MSBNK-Fac_Eng_Univ_Tokyo-{record}.txt'
        parsed=parse_massbank(f);md=parsed['metadata']
        out.append(dict(compound=ident,name_zh=name,accession=md['ACCESSION'][0],
          dataset_version='MassBank-data 2025.05.1',retrieved_date='2026-10-16',
          original_url='https://raw.githubusercontent.com/MassBank/MassBank-data/2025.05.1/Fac_Eng_Univ_Tokyo/'+f.name,
          license=md['LICENSE'][0], authors=md['AUTHORS'][0],
          instrument=md['AC$INSTRUMENT'][0],ionization='EI 70 eV, positive MS',
          peak_count=len(parsed['peaks']),sha256=hashlib.sha256(f.read_bytes()).hexdigest(),
          modifications='原始txt未改；派生峰表仅提取m/z和原强度；查询模拟改动另见queries.json'))
    return out

# Minimal native SVG plots keep every label and shape editable without a plotting dependency.
def svg_start(title, subtitle, width=1160, height=720):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
      '<style>text{font-family:Arial,"PingFang SC","Microsoft YaHei",sans-serif;fill:#203044} .small{font-size:15px}.label{font-size:18px}.title{font-size:25px;font-weight:700}</style>',
      f'<rect width="{width}" height="{height}" fill="#f7fafc"/>',
      f'<text x="44" y="44" class="title">{html.escape(title)}</text>',
      f'<text x="44" y="76" class="small">{html.escape(subtitle)}</text>']

def render_figures(refs, queries, results, rt):
    # Figure 1: EI similarity and evidence conflict, selected compact examples.
    s=svg_start('相似谱图不等于唯一结构：四种证据结局',
       '真实公开EI库谱 + 明确标记的模拟查询/RI；教学阈值不能解释为概率',height=760)
    examples=[1,2,3,4]
    labels=['Q2 关键离子衰减：排序改变','Q3 间/对二甲苯：保留歧义',
            'Q4 无RI：只给候选','Q5 RI冲突：拒识']
    for j,k in enumerate(examples):
        x0=44+(j%2)*558;y0=106+(j//2)*294
        s += [f'<rect x="{x0}" y="{y0}" width="530" height="270" rx="14" fill="white" stroke="#d6e1eb"/>',
              f'<text x="{x0+18}" y="{y0+31}" class="label">{labels[j]}</text>']
        rows=results[k]['evidence']
        for n,r in enumerate(rows):
            yy=y0+66+n*35
            s += [f'<text x="{x0+18}" y="{yy+13}" class="small">{r["candidate"]}</text>',
                  f'<rect x="{x0+133}" y="{yy}" width="{r["cosine"]*245:.2f}" height="11" fill="#2a76a6"/>',
                  f'<text x="{x0+386}" y="{yy+11}" class="small">c={r["cosine"]:.4f}</text>']
            if r['fused_score'] is not None:
                s += [f'<rect x="{x0+133}" y="{yy+13}" width="{r["fused_score"]*245:.2f}" height="7" fill="{"#db8b33" if r["eligible"] else "#c9cfd5"}"/>']
        s += [f'<text x="{x0+18}" y="{y0+231}" class="small">{html.escape(results[k]["reason_zh"][:30])}</text>',
              f'<text x="{x0+18}" y="{y0+253}" class="small">余弦Top-1: {results[k]["baseline_forced_top1"]}；RI: {queries[k]["ri"] if queries[k]["ri"] is not None else "缺失"}</text>']
    s += ['<text x="44" y="726" class="small">蓝：余弦；橙：合格候选融合分；灰：不合格融合分。Q2为故意设计的扰动，不能估计真实识别性能。</text>','</svg>']
    (RESULTS/'evidence_failures.svg').write_text('\n'.join(s),encoding='utf-8')
    # Figure 2: full raw EI spectra; plot mirrored p vs m to show close similarity.
    p=next(r for r in refs if r['id']=='p-xylene');m=next(r for r in refs if r['id']=='m-xylene')
    s=svg_start('公开EI参考谱：间二甲苯与对二甲苯高度相似',
       'MassBank JP000208 / JP000209，EI 70 eV；CC BY-NC-SA；镜像显示原始强度，非新测数据',height=600)
    x=lambda mz: 74+(mz-20)/100*1000
    y0=310
    s += [f'<path d="M74 {y0} H1080" stroke="#7a8898"/>']
    for ref,sign,col in [(p,-1,'#2a76a6'),(m,1,'#db8b33')]:
        for mz,intensity in ref['peaks']:
            xx=x(mz);yy=y0+sign*intensity*1.65
            s.append(f'<path d="M{xx:.2f} {y0} V{yy:.2f}" stroke="{col}" stroke-width="3"/>')
            if intensity>15:
                s.append(f'<text x="{xx-7:.2f}" y="{yy+(-9 if sign<0 else 22):.2f}" class="small">{mz:g}</text>')
    for tick in range(20,121,10):
        xx=x(tick);s.append(f'<text x="{xx-10}" y="535" class="small">{tick}</text>')
    s += ['<text x="80" y="118" class="label">上：对二甲苯（p-xylene）</text>',
          '<text x="80" y="490" class="label">下：间二甲苯（m-xylene）</text>',
          '<text x="1060" y="567" class="small">m/z</text>',
          f'<text x="585" y="118" class="label">稀疏匹配余弦 c = {cosine_sparse(p["peaks"],m["peaks"])[0]:.6f}</text>',
          '<text x="80" y="592" class="small">数据作者：TAJIMA S, GUNMA COLLEGE OF TECHNOLOGY；MassBank-data 2025.05.1</text>','</svg>']
    (RESULTS/'reference_mirror.svg').write_text('\n'.join(s),encoding='utf-8')
    # Figure 3: residuals at held-out simulated checkpoints.
    s=svg_start('内标RT对齐：未参与拟合的模拟检查点残差',
       '仿射漂移是人为设定；四内标拟合，三个检查点只用于检查；全是教学模拟',height=540)
    before=[r['before_residual_min']*60 for r in rt['holdout_simulated_checkpoints']]
    after=[r['after_residual_min']*60 for r in rt['holdout_simulated_checkpoints']]
    maxv=max(before)*1.2
    for j,(v,w) in enumerate(zip(before,after)):
        yy=150+j*100
        s += [f'<text x="55" y="{yy+20}" class="label">CHECK{j+1}</text>',
              f'<rect x="190" y="{yy}" width="{v/maxv*700}" height="26" fill="#d18841"/>',
              f'<text x="{200+v/maxv*700}" y="{yy+20}" class="small">对齐前 {v:.3f} s</text>',
              f'<rect x="190" y="{yy+34}" width="{max(1,abs(w)/maxv*700)}" height="18" fill="#277d9c"/>',
              f'<text x="215" y="{yy+49}" class="small">对齐后 {w:.3f} s（带符号）</text>']
    s += [f'<text x="55" y="487" class="label">检查点RMSE：{rt["check_rmse_before_min"]*60:.3f} s → {rt["check_rmse_after_min"]*60:.3f} s</text>',
          '<text x="55" y="517" class="small">仅说明这组人为漂移的纠正效果，不能外推至真实保留时间漂移。</text>','</svg>']
    (RESULTS/'rt_alignment.svg').write_text('\n'.join(s),encoding='utf-8')

def main():
    RESULTS.mkdir(parents=True,exist_ok=True)
    refs=load_references();queries=build_teaching_queries(refs)
    results=[decide(q,refs) for q in queries];rt=rt_case()
    write_json(DATA/'references.json',refs);write_json(DATA/'queries.json',queries)
    write_json(DATA/'source_manifest.json',source_manifest())
    write_json(DATA/'teaching_ri.json',dict(origin='本文件所有RI均为教学模拟，不来自原始谱记录；假设同一非极性柱/相同方法，仅演示规则。',
                   reference_ri={r['id']:r['ri'] for r in refs},unknown_ri={q['id']:q['ri'] for q in queries}))
    write_json(RESULTS/'results.json',dict(data_boundary='Only four public MassBank reference EI spectra are experimental. Queries, RT, RI, errors and stress cases are simulated; not independent validation.',
                 rules=RULES, results=results,rt_alignment=rt))
    write_csv(RESULTS/'candidate_evidence_matrix.csv',
              [dict(query_id=r['query_id'],**row) for r in results for row in r['evidence']])
    write_csv(RESULTS/'decision_comparison.csv',
              [dict(query_id=r['query_id'],simulation_source_label=r['source_label'],
                    baseline_forced_top1=r['baseline_forced_top1'],fused_selected=r['selected'],
                    fused_status=r['status'],explanation=r['reason_zh']) for r in results])
    write_csv(RESULTS/'rt_residuals.csv',
              [dict(set='fitted_internal_standard',**r) for r in rt['calibration']]+
              [dict(set='simulated_holdout_checkpoint',**r) for r in rt['holdout_simulated_checkpoints']])
    render_figures(refs,queries,results,rt)
    lines=['CH10教学案例运行成功', 'Python标准库实现；随机数未使用；输入及输出可复现。',
      '数据边界：4条MassBank真实参考EI谱；全部查询、RT、RI为模拟；不能计算真实鉴定性能。',
      '规则：'+json.dumps(RULES,ensure_ascii=False)]
    for r in results:
        lines.append(f'{r["query_id"]}: baseline={r["baseline_forced_top1"]}; fused={r["selected"]}; status={r["status"]}')
    lines.extend([f'RT fitted correction a={rt["correction_model"]["a"]:.12f}, b={rt["correction_model"]["b"]:.12f}',
      f'RT simulated checkpoint RMSE: {rt["check_rmse_before_min"]:.9f} min -> {rt["check_rmse_after_min"]:.9f} min',
      '数据许可：MassBank原始记录 CC BY-NC-SA；保留作者和来源。'])
    log='\n'.join(lines)+'\n';(RESULTS/'run.log').write_text(log,encoding='utf-8');print(log)
    return results,rt

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.parse_args();main()
