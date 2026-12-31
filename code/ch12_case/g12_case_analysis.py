#!/usr/bin/env python3
"""G12 case analysis: Kang et al. (2018) GSE96583 PBMC data.

Inputs are the public GEO files for GSE96583, placed under --data-dir as downloaded:
  GSE96583_batch1.total.tsne.df.tsv.gz, GSE96583_batch2.total.tsne.df.tsv.gz,
  GSE96583_batch1.genes.tsv.gz, GSE96583_batch2.genes.tsv.gz,
  raw_extracted/GSM2560245_A.mat.gz ... GSM2560249_2.2.mtx.gz + barcodes.

Outputs are small, auditable summary tables and a JSON of headline numbers.
This script is intentionally self-contained (NumPy/SciPy/pandas only).
"""
import argparse, gzip, json, warnings
from pathlib import Path
warnings.filterwarnings('ignore')
import numpy as np
import pandas as pd
import scipy.io as sio
from scipy import sparse, stats

MARKERS = ['ISG15','IFIT1','IFIT2','IFIT3','MX1','OAS1','IRF7','STAT1','IFITM3','CXCL10']
SELECT = ['ISG15','IFIT1','MX1','IRF7']


def bh(p):
    p = np.asarray(p, float); n = p.size; order = np.argsort(p)
    q = np.empty(n); ranked = p[order] * n / np.arange(1, n + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    q[order] = np.minimum(ranked, 1.0)
    return q


def read_meta(root):
    """Read GEO metadata and create library-unique cell ids.

    GEO's batch1/2 tables append an extra '1' to a few colliding barcodes
    (e.g. ...-1 -> ...-11).  Barcodes are only unique inside a library.
    """
    b1 = pd.read_csv(root/'GSE96583_batch1.total.tsne.df.tsv.gz', sep='\t', index_col=0)
    b1['barcode'] = [str(i)[:-1] if str(i).endswith('-11') else str(i) for i in b1.index]
    b1['cell_id'] = b1['batch'].astype(str) + '|' + b1['barcode'].astype(str)
    b2 = pd.read_csv(root/'GSE96583_batch2.total.tsne.df.tsv.gz', sep='\t', index_col=0)
    b2['barcode'] = [str(i)[:-1] if str(i).endswith('-11') else str(i) for i in b2.index]
    b2['cell_id'] = b2['stim'].astype(str) + '|' + b2['barcode'].astype(str)
    assert b1['cell_id'].is_unique and b2['cell_id'].is_unique
    return b1, b2


def load_mtx(path):
    with gzip.open(path, 'rb') as fh:
        return sparse.csc_matrix(sio.mmread(fh))


def read_barcodes(path):
    return pd.read_csv(path, header=None)[0].astype(str).tolist()


def batch2(root, meta, out):
    genes = pd.read_csv(root/'GSE96583_batch2.genes.tsv.gz', sep='\t', header=None, names=['ens','symbol'])
    Xs, bars = [], []
    for fname, gsm in [('GSM2560248_2.1.mtx.gz','GSM2560248'), ('GSM2560249_2.2.mtx.gz','GSM2560249')]:
        b = read_barcodes(root/'raw_extracted'/f'{gsm}_barcodes.tsv.gz')
        X = load_mtx(root/'raw_extracted'/fname); bars.append(b); Xs.append(X)
    X = sparse.hstack(Xs, format='csc')
    # Order: first the 14,619 control matrix columns, then the 14,446 stimulated columns.
    q = []
    for label, b in zip(['ctrl','stim'], bars):
        part = meta[meta['stim']==label].set_index('barcode').loc[b].copy()
        part['barcode'] = part.index.astype(str)
        part['library'] = label; part['cell_id'] = label + '|' + part['barcode'].astype(str)
        q.append(part)
    q = pd.concat(q)
    lib = np.asarray(X.sum(axis=0)).ravel().astype(float)
    det = np.asarray((X > 0).sum(axis=0)).ravel()
    q['library_size'] = lib; q['genes_detected'] = det
    q['multiplets'] = q['multiplets'].astype(str)
    q.to_csv(out/'batch2_cell_metadata_qc.csv', index=False)

    # Which barcode strings are ambiguous between the two libraries?
    collisions = len(set(bars[0]) & set(bars[1]))

    base_mask = q['multiplets'].eq('singlet') & q['cell'].notna()
    base = q.loc[base_mask].reset_index(drop=True)
    Xbase = X[:, base_mask.to_numpy()]
    comp = pd.crosstab([base['ind'].astype(str), base['stim']], base['cell'])
    compfrac = comp.div(comp.sum(axis=1), axis=0)
    compfrac.to_csv(out/'batch2_composition_by_donor_condition.csv')
    # paired difference per cell type
    comp_stats=[]
    for ct in compfrac.columns:
        w=compfrac[ct].unstack(1); d=w['stim']-w['ctrl']
        try: p=float(stats.ttest_1samp(d,0).pvalue)
        except Exception: p=np.nan
        comp_stats.append(dict(celltype=ct, ctrl=float(w['ctrl'].mean()), stim=float(w['stim'].mean()),
                               diff=float(d.mean()), sd=float(d.std(ddof=1)), p=p))
    pd.DataFrame(comp_stats).to_csv(out/'batch2_composition_paired_stats.csv', index=False)

    # Pseudobulk: sum raw UMI by donor x condition x cell type; log2 CPM with a 0.5 prior.
    keys = ['ind','stim','cell']
    groups = base[keys].drop_duplicates().sort_values(keys).reset_index(drop=True)
    groups['gid'] = np.arange(len(groups))
    # encode group membership via categorical codes
    gidx = base[keys].merge(groups[keys+['gid']], on=keys, how='left')['gid'].to_numpy()
    B = sparse.csr_matrix((np.ones(len(base)), (np.arange(len(base)), gidx)), shape=(len(base), len(groups)))
    PB = (Xbase @ B).toarray().T  # groups x genes
    libPB = PB.sum(axis=1)
    lcpm = np.log2((PB + 0.5) / (libPB[:,None] + 1) * 1e6)

    # Save CD4 and CD14 pseudobulk matrices for the four headline genes and for all genes.
    counts=base.groupby(keys).size().reset_index(name='n_cells')
    counts['donor']=counts['ind'].astype(str)
    for ct in ['CD4 T cells','CD14+ Monocytes']:
        mask = groups['cell'].eq(ct).to_numpy()
        outdf = pd.DataFrame(lcpm[mask], columns=genes['symbol'].astype(str))
        outdf.insert(0,'stim',groups.loc[mask,'stim'].to_numpy())
        outdf.insert(0,'donor',groups.loc[mask,'ind'].astype(str).to_numpy())
        outdf=outdf.merge(counts.loc[counts['cell']==ct,['donor','stim','n_cells']],on=['donor','stim'],how='left')
        outdf.to_csv(out/f'batch2_{ct.replace(" ","_").replace("+","plus")}_pseudobulk_lcpm.csv.gz', index=False, compression='gzip')

    # all-gene paired t test for CD4 T cells, with BH over genes detected at mean CPM > 10
    mask=groups['cell'].eq('CD4 T cells').to_numpy()
    g=groups.loc[mask].copy(); Y=lcpm[mask]
    gw=g.copy(); gw['donor']=gw['ind'].astype(str)
    wide = gw.pivot(index='donor', columns='stim', values='gid').dropna()
    # Build paired differences from gid order
    ctrl_i=wide['ctrl'].astype(int).to_numpy(); stim_i=wide['stim'].astype(int).to_numpy()
    D = lcpm[stim_i]-lcpm[ctrl_i]
    meanD=np.mean(D,axis=0); sdD=np.std(D,axis=0,ddof=1); se=sdD/np.sqrt(len(D)); t=meanD/se
    p=2*stats.t.sf(np.abs(t), len(D)-1)
    # expressed filter: mean raw CPM > 10 in any group
    rawcpm=(PB/libPB[:,None]*1e6); meanCPM=rawcpm.mean(axis=0)
    qv=np.full(len(p),np.nan); keep=meanCPM>10; qv[keep]=bh(p[keep]); de=pd.DataFrame({'symbol':genes['symbol'].astype(str),'ens':genes['ens'].astype(str),
                                'mean_log2FC':meanD,'sd_log2FC':sdD,'t':t,'p':p,'q':qv,'meanCPM':meanCPM})
    de['keep']=keep
    de=de.sort_values('p')
    de.to_csv(out/'batch2_cd4_donor_paired_de.csv.gz',index=False,compression='gzip')

    # marker tables + naive cell-level p for CD4 ISG15
    sym2row={str(s):i for i,s in enumerate(genes['symbol'].astype(str))}
    # single-cell log1p CP10K for ISG15 and IFIT1 (only CD4, singlets)
    selbase=base['cell'].eq('CD4 T cells').to_numpy()
    x_isg=sparse.csr_matrix(Xbase[:,selbase]).getrow(sym2row['ISG15']).toarray().ravel()
    libc=base['library_size'].to_numpy()[selbase]; x_isg=np.log1p(x_isg/libc*1e4)
    st=base.loc[selbase,'stim'].to_numpy()
    a=x_isg[st=='stim']; b=x_isg[st=='ctrl']
    wt=stats.ttest_ind(a,b,equal_var=False)
    summary={
      'batch2_total_droplets':int(X.shape[1]), 'batch2_control_droplets':int(len(bars[0])), 'batch2_stim_droplets':int(len(bars[1])),
      'batch2_singlets':int((q['multiplets']=='singlet').sum()), 'batch2_singlets_labeled':int(len(base)),
      'batch2_celltype_labeled':int(q['cell'].notna().sum()), 'batch2_barcode_collisions':int(collisions),
      'cd4_singlets':int((base['cell']=='CD4 T cells').sum()), 'cd14_singlets':int((base['cell']=='CD14+ Monocytes').sum()),
      'cd4_donors':int(g['ind'].nunique()), 'cd4_donor_condition_groups':int(len(g)),
      'isg15_cd4_ctrl_mean_log1p':'%.4f'%b.mean(),'isg15_cd4_stim_mean_log1p':'%.4f'%a.mean(),
      'isg15_cd4_celllevel_welch_t':'%.2f'%wt.statistic,'isg15_cd4_celllevel_log10p_asymptotic':'%.1f'%(-wt.statistic**2/(2*np.log(10))),
      'cd4_de_genes_meanCPM_gt10':int((meanCPM>10).sum()),'cd4_de_FDR05':int((qv[keep]<0.05).sum()),
    }
    for gene in SELECT:
        r=sym2row[gene]
        for ct in ['CD4 T cells','CD14+ Monocytes']:
            cmask=groups['cell'].eq(ct).to_numpy()
            ww=pd.DataFrame({'d':groups.loc[cmask,'ind'].astype(str).to_numpy(),'s':groups.loc[cmask,'stim'].to_numpy(),'v':lcpm[cmask,r]})
            pvv=ww.pivot(index='d',columns='s',values='v'); dd=pvv['stim']-pvv['ctrl']
            tt=stats.ttest_1samp(dd,0); ci=stats.t.interval(0.95,len(dd)-1,loc=dd.mean(),scale=dd.std(ddof=1)/np.sqrt(len(dd)))
            summary[f'{gene}_{ct}_mean_lcpm_ctrl']=float(pvv['ctrl'].mean()); summary[f'{gene}_{ct}_mean_lcpm_stim']=float(pvv['stim'].mean())
            summary[f'{gene}_{ct}_diff']=float(dd.mean()); summary[f'{gene}_{ct}_ci_low']=float(ci[0]); summary[f'{gene}_{ct}_ci_high']=float(ci[1]); summary[f'{gene}_{ct}_p']=float(tt.pvalue)
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    return dict(q=q,base=base,comp=comp,comp_stats=pd.DataFrame(comp_stats),groups=groups,lcpm=lcpm,
                de=de,summary=summary,genes=genes,lib=lib,X=X,bars=bars)


def batch1(root, meta, out):
    genes=pd.read_csv(root/'GSE96583_batch1.genes.tsv.gz',sep='\t',header=None,names=['ens','symbol'])
    Xs=[]; parts=[]
    for b,gsm in [('A','GSM2560245'),('B','GSM2560246'),('C','GSM2560247')]:
        bars=read_barcodes(root/'raw_extracted'/f'{gsm}_barcodes.tsv.gz')
        X=load_mtx(root/'raw_extracted'/f'{gsm}_{b}.mat.gz')
        mm=meta[meta['batch']==b].set_index('barcode').loc[bars].copy()
        mm['library']=b; mm['barcode']=bars; mm['cell_id']=b+'|'+mm['barcode'].astype(str)
        Xs.append(X); parts.append(mm)
    X=sparse.hstack(Xs,format='csc'); q=pd.concat(parts)
    lib=np.asarray(X.sum(axis=0)).ravel().astype(float); det=np.asarray((X>0).sum(axis=0)).ravel()
    q['library_size']=lib; q['genes_detected']=det
    q.to_csv(out/'batch1_cell_metadata_qc.csv',index=False)
    base_mask=q['multiplets'].eq('singlet') & q['cell.type'].notna() & q['ind'].notna()
    base=q.loc[base_mask].reset_index(drop=True)
    Xbase=X[:,base_mask.to_numpy()]
    base['donor']=base['ind'].astype(int).astype(str)
    # composition counts, all donor x batch
    cc=base.groupby(['donor','batch','cell.type']).size().reset_index(name='n')
    cc.to_csv(out/'batch1_composition_counts.csv',index=False)
    # CD4 pseudobulk 16 groups
    c4_mask=base['cell.type'].eq('CD4 T cells').to_numpy()
    c4=base.loc[c4_mask].reset_index(drop=True)
    groups=c4.groupby(['donor','batch']).size().reset_index(name='n_cells').sort_values(['donor','batch']).reset_index(drop=True)
    groups['library']=groups['batch']
    # use raw UMI sums
    key=(c4['donor'].astype(str)+'|'+c4['batch'].astype(str)).tolist()
    gid_keys=list(groups['donor'].astype(str)+'|'+groups['batch'].astype(str)); gi={k:i for i,k in enumerate(gid_keys)}
    gidx=np.array([gi[k] for k in key]); B=sparse.csr_matrix((np.ones(len(c4)),(np.arange(len(c4)),gidx)),shape=(len(c4),len(groups)))
    PB=(Xbase[:,c4_mask]@B).toarray().T; libPB=PB.sum(axis=1)
    lcpm=np.log2((PB+0.5)/(libPB[:,None]+1)*1e6)
    # design: intercept + donor fixed + batch A/B (C reference)
    D=np.ones((len(groups),1)); cols=['intercept']
    donors=sorted(groups['donor'].unique(),key=int)
    for d in donors[1:]:
        D=np.column_stack([D,(groups['donor'].astype(str)==d).astype(float)]); cols.append('donor_'+d)
    for b in ['A','B']:
        D=np.column_stack([D,(groups['batch']==b).astype(float)]); cols.append('batch_'+b)
    rank=int(np.linalg.matrix_rank(D)); dfres=int(len(groups)-rank)
    # without bridge C: do donor + batch have full rank?
    keep=groups['batch'].ne('C').to_numpy()
    DnoC=D[keep][:,[0]+list(range(1,8))+[8,9]] if False else None
    # build simpler reduced design manually for A/B only
    gAB=groups[keep].copy(); DAB=np.ones((len(gAB),1)); abcols=['intercept']
    for d in sorted(gAB['donor'].unique(),key=int)[1:]:
        DAB=np.column_stack([DAB,(gAB['donor'].astype(str)==d).astype(float)]); abcols.append('donor_'+d)
    DAB=np.column_stack([DAB,(gAB['batch']=='B').astype(float)]); abcols.append('batch_B')
    rankAB=int(np.linalg.matrix_rank(DAB)); dfAB=int(len(gAB)-rankAB)
    # OLS batch test (2 df) for each gene
    Bhat=np.linalg.pinv(D)@lcpm; resid=lcpm-D@Bhat; rss=np.sum(resid**2,axis=0)
    D0=D[:,:-2]; B0=np.linalg.pinv(D0)@lcpm; rss0=np.sum((lcpm-D0@B0)**2,axis=0)
    F=((rss0-rss)/2)/(rss/dfres); p=stats.f.sf(F,2,dfres)
    rawcpm=PB/libPB[:,None]*1e6; meanCPM=rawcpm.mean(axis=0); keepg=meanCPM>10
    qv=np.full(len(p),np.nan); qv[keepg]=bh(p[keepg])
    bt=pd.DataFrame({'symbol':genes['symbol'].astype(str),'ens':genes['ens'].astype(str),'meanCPM':meanCPM,
                     'batchA_vsC_log2FC':Bhat[-2],'batchB_vsC_log2FC':Bhat[-1],'F':F,'p':p,'q':qv,'keep':keepg}).sort_values('F',ascending=False)
    bt.to_csv(out/'batch1_cd4_batch_tests.csv',index=False)
    # save pseudobulk matrix for 5000-ish genes later; full compressed matrix too big is fine
    pd.DataFrame(lcpm[:,keepg],columns=genes.loc[keepg,'symbol'].astype(str)).assign(donor=groups['donor'].values,batch=groups['batch'].values,n_cells=groups['n_cells'].values).to_csv(out/'batch1_cd4_pseudobulk_lcpm_expressed.csv.gz',index=False,compression='gzip')
    # PCA after donor removal, unscaled and z-scored
    Yadj=lcpm-D0@B0; Yadj=Yadj-Yadj.mean(axis=0)
    u,s,vt=np.linalg.svd(Yadj[:,keepg],full_matrices=False)
    pcvar=(s*s/np.sum(s*s))
    Z=Yadj[:,keepg]/Yadj[:,keepg].std(axis=0,ddof=1); u2,s2,vt2=np.linalg.svd(Z,full_matrices=False); pcvar2=(s2*s2/np.sum(s2*s2))
    pcdf=pd.DataFrame({'donor':groups['donor'],'batch':groups['batch'],'n_cells':groups['n_cells'],
                       'pc1':u[:,0]*s[0],'pc2':u[:,1]*s[1],'zpc1':u2[:,0]*s2[0],'zpc2':u2[:,1]*s2[1]})
    pcdf.to_csv(out/'batch1_cd4_donor_adjusted_pca.csv',index=False)
    summary={
      'batch1_droplets':int(X.shape[1]),'batch1_singlets':int((q['multiplets']=='singlet').sum()),
      'batch1_singlets_labeled':int(len(base)),'batch1_model_cells':int(len(c4)),
      'batch1_cd4_groups':int(len(groups)),'batch1_cd4_donors':int(groups['donor'].nunique()),
      'batch1_design_rank':rank,'batch1_design_columns':D.shape[1],'batch1_residual_df':dfres,
      'batch1_without_C_rank':rankAB,'batch1_without_C_columns':DAB.shape[1],'batch1_without_C_residual_df':dfAB,
      'batch1_genes_tested':int(keepg.sum()),'batch1_FDR05':int((qv[keepg]<0.05).sum()),
      'batch1_PC1_variance':float(pcvar[0]),'batch1_PC2_variance':float(pcvar[1]),
      'batch1_zPC1_variance':float(pcvar2[0]),'batch1_zPC2_variance':float(pcvar2[1]),
    }
    for b in ['A','B','C']:
        m=groups['batch'].eq(b); summary[f'batch1_PC1_mean_{b}']=float(pcdf.loc[m,'pc1'].mean()); summary[f'batch1_zPC1_mean_{b}']=float(pcdf.loc[m,'zpc1'].mean())
    # composition pooled and group-shift summary
    frac=cc.pivot_table(index=['donor','batch'],columns='cell.type',values='n',fill_value=0)
    frac=frac.div(frac.sum(axis=1),axis=0); frac.to_csv(out/'batch1_composition_fractions.csv');
    summary['batch1_barcode_collisions']=int(14030-len(set(q['barcode'])))
    (out/'batch1_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    return q,base,groups,lcpm,bt,pd.DataFrame(pcdf),summary


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--data-dir',required=True,type=Path); ap.add_argument('--out',required=True,type=Path)
    args=ap.parse_args(); args.out.mkdir(parents=True,exist_ok=True)
    b1m,b2m=read_meta(args.data_dir)
    b2=batch2(args.data_dir,b2m,args.out)
    b1=batch1(args.data_dir,b1m,args.out)
    print('Wrote outputs to',args.out)
    print(json.dumps(b2['summary'],ensure_ascii=False,indent=2)[:2000])
    print(json.dumps(b1[-1],ensure_ascii=False,indent=2))
if __name__=='__main__': main()
