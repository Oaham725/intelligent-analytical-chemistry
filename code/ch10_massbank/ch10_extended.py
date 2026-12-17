#!/usr/bin/env python3
"""Extension: seven real public EI references, leave-one-compound-out stress tests.

All query spectra and all RI values are simulated. No performance claim about
independent real measurements is supported. Rules are frozen from ch10.py;
parameter sweeps are reported in full, never selected to improve the headline.
"""
from __future__ import annotations
import csv
import hashlib
import html
import itertools
import json
import math
from pathlib import Path
import random
from collections import Counter, defaultdict
import ch10 as base

DATA=base.DATA
OUT=base.ROOT/'results'/'extended'
EXTRA_RECORDS=[('benzene','苯','JP002103',650.),
               ('toluene','甲苯','JP004693',760.),
               ('cumene','异丙苯','JP001537',930.)]
# Declared before the experiment; none of these parameters is optimized.
DESIGN=dict(schema_version=2,seed=20261016,replicates_per_compound=10,
    noise_sigma_grid=[0.,.05,.15,.30], missing_fraction_grid=[0.,.10,.30,.50],
    threshold_cosine_grid=[.8,.9,.95,.99,.999],threshold_ri_window_grid=[5.,10.,20.,40.],
    threshold_noise_sigma=.15,threshold_missing_fraction=.10,
    pairing_policy='Same compound/repeat uses the same shuffled deletion order and Gaussian draws across all sigma/missing settings.',
    primary_rules=dict(base.RULES), selection_policy='No optimized threshold is selected; original defaults are retained.',
    boundary='All query spectra derive from the reference records; RI values and perturbations are teaching simulations. No independent real-sample accuracy is estimated.')

def load_extended_references():
    refs=base.load_references()
    for ident,name,record,ri in EXTRA_RECORDS:
        parsed=base.parse_massbank(DATA/'raw'/f'MSBNK-Fac_Eng_Univ_Tokyo-{record}.txt')
        refs.append(dict(id=ident,name_zh=name,accession=parsed['metadata']['ACCESSION'][0],
                         peaks=parsed['peaks'],ri=ri,ri_origin='teaching simulation; not a measured/library RI'))
    return refs

def manifest():
    records=base.source_manifest()
    for ident,name,record,_ in EXTRA_RECORDS:
        f=DATA/'raw'/f'MSBNK-Fac_Eng_Univ_Tokyo-{record}.txt';p=base.parse_massbank(f);md=p['metadata']
        records.append(dict(compound=ident,name_zh=name,accession=md['ACCESSION'][0],
            dataset_version='MassBank-data 2025.05.1',retrieved_date='2026-10-16',
            original_url='https://raw.githubusercontent.com/MassBank/MassBank-data/2025.05.1/Fac_Eng_Univ_Tokyo/'+f.name,
            license=md['LICENSE'][0],authors=md['AUTHORS'][0],instrument=md['AC$INSTRUMENT'][0],
            ionization='EI 70 eV, positive MS',peak_count=len(p['peaks']),
            sha256=hashlib.sha256(f.read_bytes()).hexdigest(),
            modifications='原始txt未改；派生查询含明确模拟扰动；所有RI均教学模拟'))
    return records

def stable_seed(compound, repeat):
    payload=f'{DESIGN["seed"]}|{compound}|{repeat}'
    return int(hashlib.sha256(payload.encode()).hexdigest()[:16],16)

def make_query(ref,sigma=0.,missing_fraction=0.,repeat=0):
    """Fixed mass shift; random peak deletion and multiplicative Gaussian noise.

    Exactly round(n*missing_fraction) peaks are sampled without replacement.
    There is no artificial protection of the base peak. Remaining intensity is
    I*max(0,1+Normal(0,sigma)); negative factors are clipped, not resampled.
    Within each compound/repeat the deletion order and Gaussian draws are
    reused across settings, so deletion is nested and noise comparisons paired.
    """
    if sigma<0 or not 0<=missing_fraction<=1:
        raise ValueError('sigma>=0 and 0<=missing_fraction<=1 required')
    rng=random.Random(stable_seed(ref['id'],repeat))
    peaks=ref['peaks'];order=list(range(len(peaks)));rng.shuffle(order)
    removed=set(order[:round(len(peaks)*missing_fraction)])
    gaussian=[rng.gauss(0.,1.) for _ in peaks]
    out=[[mz+.04,intensity*max(0.,1+sigma*gaussian[index])]
         for index,(mz,intensity) in enumerate(peaks) if index not in removed]
    return dict(id=f'{ref["id"]}_s{sigma:g}_d{missing_fraction:g}_r{repeat}',
        source_label=ref['id'],peaks=out,ri=ref['ri'],
        data_origin='teaching simulation from '+ref['accession']+'; simulated RI; not an independent measurement',
        sigma=sigma,missing_fraction=missing_fraction,repeat=repeat,removed_peak_count=len(removed))

def exclude_compound(refs,heldout):
    # Group by compound identity. This also removes every record if more than
    # one spectrum of the same compound is added later.
    filtered=[r for r in refs if r['id']!=heldout]
    if any(r['id']==heldout for r in filtered):raise AssertionError('compound leakage')
    return filtered

def outcome(result,source,mode):
    if result['selected'] is not None:
        if mode=='open_set': return 'false_accept_outside_library'
        return 'source_label_returned' if result['selected']==source else 'wrong_library_candidate'
    if result['status']=='ambiguous':return 'ambiguity_retained'
    if result['status']=='candidate_only_missing_ri':return 'missing_evidence'
    return 'rejected'

def compact_result(query,refs,mode,rules=None):
    result=base.decide(query,refs,rules)
    qual=sorted([r for r in result['evidence'] if r['eligible']],key=lambda r:-r['fused_score'])
    top=result['evidence'][0]
    return dict(query_id=query['id'],source_compound=query['source_label'],mode=mode,
        library_size=len(refs),excluded_compound=query['source_label'] if mode=='open_set' else '',
        source_present_in_library=any(r['id']==query['source_label'] for r in refs),
        sigma=query['sigma'],missing_fraction=query['missing_fraction'],repeat=query['repeat'],
        remaining_peak_count=len(base.clean_peaks(query['peaks'])),
        top_cosine_candidate=top['candidate'],top_cosine=top['cosine'],
        selected_candidate=result['selected'],status=result['status'],
        outcome=outcome(result,query['source_label'],mode),
        leading_fused_candidate=qual[0]['candidate'] if qual else '',
        leading_fused_score=qual[0]['fused_score'] if qual else None,
        fused_margin=qual[0]['fused_score']-qual[1]['fused_score'] if len(qual)>1 else None,
        qualified_candidate_count=len(qual),reason_zh=result['reason_zh'])

def summarize(rows,groups):
    buckets=defaultdict(list)
    for r in rows:buckets[tuple(r[k] for k in groups)].append(r)
    out=[]
    fields=['source_label_returned','wrong_library_candidate','false_accept_outside_library',
            'ambiguity_retained','missing_evidence','rejected']
    for keys,items in sorted(buckets.items(),key=lambda kv:str(kv[0])):
        counts=Counter(r['outcome'] for r in items)
        out.append(dict(zip(groups,keys),query_count=len(items),
            **{key:counts[key] for key in fields},
            mean_highest_cosine=sum(r['top_cosine'] for r in items)/len(items)))
    return out

def pairwise_matrix(refs):
    return [dict(query_compound=q['id'],reference_compound=r['id'],
                 cosine=base.cosine_sparse(q['peaks'],r['peaks'],base.RULES['mz_tolerance_da'])[0],
                 delta_simulated_ri=abs(q['ri']-r['ri'])) for q in refs for r in refs]

def clean_loco(refs):
    rows=[];evidence=[]
    for r in refs:
        q=make_query(r)
        for mode,lib in [('closed_set',refs),('open_set',exclude_compound(refs,r['id']))]:
            rows.append(compact_result(q,lib,mode))
            details=base.decide(q,lib)
            for d in details['evidence']:
                evidence.append(dict(query_compound=r['id'],mode=mode,**d))
    return rows,evidence

def noise_experiment(refs):
    rows=[]
    for sigma,missing,repeat,ref in itertools.product(DESIGN['noise_sigma_grid'],
             DESIGN['missing_fraction_grid'],range(DESIGN['replicates_per_compound']),refs):
        q=make_query(ref,sigma,missing,repeat)
        for mode,lib in [('closed_set',refs),('open_set',exclude_compound(refs,ref['id']))]:
            rows.append(compact_result(q,lib,mode))
    return rows

def threshold_experiment(refs):
    rows=[]
    # Same queries reused across threshold settings: comparisons are paired.
    # These are sensitivity analyses, not a train/validation/test procedure.
    queries=[make_query(r,DESIGN['threshold_noise_sigma'],DESIGN['threshold_missing_fraction'],k)
             for k in range(DESIGN['replicates_per_compound']) for r in refs]
    for c,window in itertools.product(DESIGN['threshold_cosine_grid'],DESIGN['threshold_ri_window_grid']):
        rules=dict(base.RULES,minimum_cosine=c,ri_window=window)
        for q in queries:
            for mode,lib in [('closed_set',refs),('open_set',exclude_compound(refs,q['source_label']))]:
                rows.append(dict(threshold_cosine=c,threshold_ri_window=window,
                                 **compact_result(q,lib,mode,rules)))
    return rows

def svg_text(s,x,y,text,css='small'):
    s.append(f'<text x="{x}" y="{y}" class="{css}">{html.escape(str(text))}</text>')

def render(refs,pairs,loco,noise_summary,threshold_summary):
    # A: full pairwise similarity matrix (no data omitted).
    labels=[r['id'] for r in refs];by={(r['query_compound'],r['reference_compound']):r['cosine'] for r in pairs}
    s=base.svg_start('七种真实公开EI谱的相似性矩阵',
       'MassBank-data 2025.05.1；全部EI 70 eV；普通原强度余弦；所有原始来源与许可见清单',width=1200,height=750)
    cell=70;x0=225;y0=160
    for i,label in enumerate(labels):
        svg_text(s,45,y0+i*cell+42,label)
        s.append(f'<text transform="translate({x0+i*cell+20},145) rotate(-30)" class="small">{label}</text>')
        for j,label2 in enumerate(labels):
            c=by[label,label2];red=int(245-180*c);green=int(249-125*c);blue=int(252-80*c)
            s.append(f'<rect x="{x0+j*cell}" y="{y0+i*cell}" width="{cell-2}" height="{cell-2}" fill="rgb({red},{green},{blue})"/>')
            s.append(f'<text x="{x0+j*cell+7}" y="{y0+i*cell+40}" font-size="14" fill="{"white" if c>.8 else "#203044"}">{c:.3f}</text>')
    svg_text(s,765,220,'最接近的异构体对：','label');svg_text(s,765,254,'m-/p-xylene: 0.997864')
    svg_text(s,765,306,'苯：主要EI峰与C8H10不同')
    svg_text(s,765,338,'甲苯—乙苯：0.808471')
    svg_text(s,765,370,'异丙苯—对二甲苯：0.330066')
    svg_text(s,45,705,'原始EI为公开实验谱；查询、RI及后续扰动均为模拟。数据许可CC BY-NC-SA，作者见extended_source_manifest.json。')
    s.append('</svg>');(OUT/'similarity_matrix.svg').write_text('\n'.join(s),encoding='utf-8')
    # B: every leave-one-compound-out decision, including all false accepts.
    s=base.svg_start('移除来源化合物后：相似库外谱仍可能被错误接纳',
       '每次从7种库移除1种，再用被移除谱派生的查询检索剩余6种；原规则与模拟RI不改',width=1280,height=690)
    fields=[('来源化合物',45),('最高余弦',260),('规则输出',435),('情境结局',780)]
    for text,x in fields:svg_text(s,x,130,text,'label')
    selected=[r for r in loco if r['mode']=='open_set']
    for i,row in enumerate(selected):
        y=168+i*61;fail=row['outcome']=='false_accept_outside_library'
        s.append(f'<rect x="35" y="{y-26}" width="1200" height="52" rx="6" fill="{"#fff1e5" if fail else "#eaf5f4"}"/>')
        svg_text(s,45,y+7,row['source_compound'])
        svg_text(s,260,y+7,f'{row["top_cosine"]:.6f}')
        svg_text(s,435,y+7,row['selected_candidate'] or '拒识')
        svg_text(s,780,y+7,'库外物被错误暂定为库内候选' if fail else ('RI冲突拒识' if row['status']=='reject_ri_conflict' else '低相似拒识'))
    svg_text(s,45,630,'4种C8H10在来源缺席时仍被错误暂定；“较大分差”不能证明真实结构在库中。','label')
    svg_text(s,45,664,'仅7个人工留一情境的行为检查；不是独立实测准确率。所有RI为模拟，未调整默认阈值以改善结果。')
    s.append('</svg>');(OUT/'leave_one_out_failures.svg').write_text('\n'.join(s),encoding='utf-8')
    # C: complete two-dimensional perturbation grid, counts rather than population rates.
    s=base.svg_start('噪声与缺峰敏感性：保留全部结果，包括失败',
       '每格70个派生查询：7种×10固定种子；不保护基峰；默认规则保持原样',width=1280,height=800)
    sigmas=DESIGN['noise_sigma_grid'];drops=DESIGN['missing_fraction_grid']
    for panel,mode,key,title in [(0,'closed_set','source_label_returned','来源保留：暂定回到来源标签 / 70'),
                                   (1,'open_set','false_accept_outside_library','来源移除：错误接纳库外物 / 70')]:
        xx=65+panel*625;yy=175
        svg_text(s,xx,120,title,'label')
        for j,drop in enumerate(drops):svg_text(s,xx+110+j*102,157,f'缺{drop:.0%}')
        for i,sigma in enumerate(sigmas):
            svg_text(s,xx-15,yy+i*102+52,f'σ={sigma:g}')
            for j,drop in enumerate(drops):
                row=next(r for r in noise_summary if r['mode']==mode and r['sigma']==sigma and r['missing_fraction']==drop)
                value=row[key];v=value/70
                col=(f'rgb(248,{int(245-90*v)},{int(238-100*v)})' if mode=='open_set' else f'rgb({int(240-160*v)},{int(249-100*v)},246)')
                x=xx+98+j*102;y=yy+i*102
                s.append(f'<rect x="{x}" y="{y}" width="96" height="96" fill="{col}"/>');svg_text(s,x+32,y+54,value,'label')
    svg_text(s,45,650,'噪声：剩余峰I × max(0, 1 + N(0, σ²))；缺峰：均匀随机删除round(n×比例)个峰。')
    svg_text(s,45,683,'同源查询回查不是独立识别性能；开集错误接纳的下降也可能来自有效信号丢失。')
    svg_text(s,45,716,'完整逐查询结果、歧义/拒识数量及阈值网格见CSV；未根据这些结果重选默认阈值。')
    s.append('</svg>');(OUT/'noise_missing_sensitivity.svg').write_text('\n'.join(s),encoding='utf-8')
    # D: sweep map under one fixed perturbation, both cost and benefit visible.
    s=base.svg_start('阈值敏感性：减少错误接纳会改变候选保留数量',
       '固定派生查询σ=.15、缺峰10%，每格70例；仅探索性对照，不按本表挑选“最佳参数”',width=1280,height=840)
    cs=DESIGN['threshold_cosine_grid'];windows=DESIGN['threshold_ri_window_grid']
    for panel,mode,key,title in [(0,'closed_set','source_label_returned','来源保留：回到来源标签 / 70'),
                                  (1,'open_set','false_accept_outside_library','来源移除：错误接纳 / 70')]:
        xx=65+panel*625;yy=175
        svg_text(s,xx,120,title,'label')
        for j,w in enumerate(windows):svg_text(s,xx+110+j*102,157,f'RI窗{w:g}')
        for i,c in enumerate(cs):
            svg_text(s,xx-15,yy+i*102+52,f'c≥{c:g}')
            for j,w in enumerate(windows):
                row=next(r for r in threshold_summary if r['mode']==mode and r['threshold_cosine']==c and r['threshold_ri_window']==w)
                value=row[key];x=xx+98+j*102;y=yy+i*102
                s.append(f'<rect x="{x}" y="{y}" width="96" height="96" fill="{"#d9eef4" if mode=="closed_set" else "#f5dec9"}"/>')
                svg_text(s,x+32,y+54,value,'label')
    svg_text(s,45,750,'默认阈值仍为c≥.8、RI窗20、融合差.03；未使用敏感性查询进行训练或阈值校准。')
    svg_text(s,45,785,'RI为模拟。部署真实分析任务需要独立真实样品、库外干扰物与实验条件相容的验证数据。')
    s.append('</svg>');(OUT/'threshold_tradeoff.svg').write_text('\n'.join(s),encoding='utf-8')

def isomer_mixture_conditioning(refs):
    """Two L2-normalized columns, not mole-fraction spectral quantitation."""
    mapping={r['id']:dict(r['peaks']) for r in refs}
    mz=sorted(set(mapping['m-xylene'])|set(mapping['p-xylene']))
    m=[mapping['m-xylene'].get(x,0.) for x in mz]
    p=[mapping['p-xylene'].get(x,0.) for x in mz]
    normalize=lambda v:[x/math.sqrt(sum(y*y for y in v)) for x in v]
    m,p=normalize(m),normalize(p)
    correlation=sum(x*y for x,y in zip(m,p))
    condition=math.sqrt((1+correlation)/(1-correlation))
    y1=[.5*x+.5*y for x,y in zip(m,p)]
    y2=[.8*x+.2*y for x,y in zip(m,p)]
    relative=math.sqrt(sum((x-y)**2 for x,y in zip(y2,y1)))/math.sqrt(sum(x*x for x in y1))
    return dict(source_accessions=['MSBNK-Fac_Eng_Univ_Tokyo-JP000208','MSBNK-Fac_Eng_Univ_Tokyo-JP000209'],
        column_preprocessing='L2 normalize each whole spectrum separately; shared union m/z coordinates',
        normalized_column_inner_product=correlation,
        kappa2_formula='sqrt((1+r)/(1-r))',two_column_condition_number=condition,
        y1_weights=[.5,.5],y2_weights=[.8,.2],
        relative_spectral_difference=relative,relative_spectral_difference_percent=relative*100,
        boundary='The weights are normalized-column coefficients, not mole fractions. This linear algebra example does not implement or validate coelution deconvolution; it omits response factors, noise, concentration and instrument variability.')

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    # Save the predeclared design before deriving any result.
    base.write_json(DATA/'extended_experiment_design.json',DESIGN)
    refs=load_extended_references();pairs=pairwise_matrix(refs)
    mixture=isomer_mixture_conditioning(refs)
    base.write_json(OUT/'isomer_mixture_conditioning.json',mixture)
    base.write_json(DATA/'extended_references.json',refs)
    base.write_json(DATA/'extended_source_manifest.json',manifest())
    loco,evidence=clean_loco(refs)
    noise=noise_experiment(refs);threshold=threshold_experiment(refs)
    noise_summary=summarize(noise,['mode','sigma','missing_fraction'])
    threshold_summary=summarize(threshold,['mode','threshold_cosine','threshold_ri_window'])
    for filename,rows in [('pairwise_cosine.csv',pairs),('leave_one_compound_out.csv',loco),
        ('leave_one_out_evidence.csv',evidence),('noise_missing_queries.csv',noise),
        ('noise_missing_summary.csv',noise_summary),('threshold_queries.csv',threshold),
        ('threshold_summary.csv',threshold_summary)]:base.write_csv(OUT/filename,rows)
    failures=[]
    for source,sigma,drop,repeat,mode,rules in [
        ('m-xylene',0.,0.,0,'open_set',dict(base.RULES)),
        ('ethylbenzene',0.,0.,0,'open_set',dict(base.RULES)),
        ('m-xylene',.15,.1,1,'closed_set',dict(base.RULES,minimum_cosine=.95))]:
        ref=next(r for r in refs if r['id']==source);q=make_query(ref,sigma,drop,repeat)
        lib=exclude_compound(refs,source) if mode=='open_set' else refs
        remaining={round(mz-.04,5) for mz,i in q['peaks']}
        failures.append(dict(query=q,mode=mode,rules=rules,
            removed_original_mz=[mz for mz,i in ref['peaks'] if round(mz,5) not in remaining],
            result=base.decide(q,lib,rules)))
    base.write_json(OUT/'selected_failure_details.json',failures)
    base.write_json(OUT/'extended_results.json',dict(boundary=DESIGN['boundary'],design=DESIGN,
        clean_leave_one_out=loco,noise_missing_summary=noise_summary,threshold_summary=threshold_summary,
        count_noise_queries=len(noise),count_threshold_queries=len(threshold),
        isomer_mixture_conditioning=mixture))
    render(refs,pairs,loco,noise_summary,threshold_summary)
    counts=Counter(r['outcome'] for r in loco if r['mode']=='open_set')
    log=['扩展案例运行成功；7条真实EI库谱；所有查询与RI仍为教学模拟。',
         '新增苯JP002103、甲苯JP004693、异丙苯JP001537；均EI70eV，CC BY-NC-SA。',
         '默认规则未更改；未进行最佳阈值选择。',
         '7个清洁留一化合物情境：'+json.dumps(counts,ensure_ascii=False),
         f'噪声/缺峰逐查询输出行数：{len(noise)}（含closed/open两种模式）。',
         f'阈值敏感性逐查询输出行数：{len(threshold)}（含closed/open两种模式）。',
         '同源查询回查不构成独立实测性能；开集失败完整保留在结果中。']
    text='\n'.join(log)+'\n';(OUT/'run.log').write_text(text,encoding='utf-8');print(text)
    return refs,loco,noise_summary,threshold_summary

if __name__=='__main__':main()
