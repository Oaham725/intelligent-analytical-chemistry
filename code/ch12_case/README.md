# G12 生物分析数据案例：GSE96583 的 PBMC / IFN-β 数据

本目录支持《智能分析化学》第12章（`docs/ch12.md`）的 **12.8.5** 与 **12.9**。它只使用公开数据，不包含任何私人数据。分析是**教学性的、可复算的描述/推断**，不是临床诊断或治疗结论。

## 一、数据来源与许可

- Kang, H. M. et al. Multiplexed droplet single-cell RNA-sequencing using natural genetic variation. *Nature Biotechnology* **36**, 89–94 (2018). DOI: [10.1038/nbt.4042](https://doi.org/10.1038/nbt.4042)。PMC 全文：<https://pmc.ncbi.nlm.nih.gov/articles/PMC5784859/>。
- GEO accession: [GSE96583](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE96583)。
- 使用文件：`GSE96583_RAW.tar`（73 MB，包含五份 10x 矩阵、五份 barcodes），以及四个 metadata/genes 文件。`GSE96583_RAW.tar` 的 SHA-256 为 `e5d41a3248a813f99d68fd5c9eb9773de7f46a83680a67f4a02d683b8955fe80`（本次下载时）。若重新下载，以 GEO 当前文件为准。

数据是 8 位系统性红斑狼疮（SLE）供者的 PBMC。批次1有三个捕获批次 A/B/C；批次2有两份 10x 文库（2.1 未刺激、2.2 IFN-β 6 h）。没有 0 h，没有多时间点，**没有健康对照**。论文说明两批使用同一批 8 位 SLE 患者，但 GEO 的供者数值编码不对应，故本稿没有按编号将两批拼接。

## 二、一键复现

环境：Python 3.12（3.10+ 应可），仅需 `numpy`、`scipy`、`pandas`。分析脚本不依赖绘图库；图 G12-2 的最终 SVG/PNG 已随本目录提供。

```bash
cd code/ch12_case
bash download_kang2018.sh             # 下载到 data/raw，约 73 MB
python g12_case_analysis.py --data-dir data/raw --out outputs
```

本目录已带 `data/`（重新计算产生的小型结果，约 11 MB），因此不下载也可以核查正文所有数字。脚本输出应复现 `data/summary.json` 与 `data/batch1_summary.json` 中的 headline；由于浮点/库版本，末位数字可能有细微差别。

- `download_kang2018.sh`：只下载上述五个文件，并把 RAW tar 解到 `raw_extracted/`。
- `g12_case_analysis.py`：从原始计数矩阵和 metadata 生成所有结果表；它是重新分析，不是作者原始代码。
- `data/`：重新计算的输出；用于查看与核对，不需要先运行原始数据。
- `figures/g12_case_figure.png` / `.svg`：图 G12-2，由同一结果表绘制（图注在正文中）。

## 三、关键处理决定（读结果前请先看）

1. **条码只在单个文库内唯一。** 批次2的两份文库有 313 个条码字符串相同；批次1的三文库之间有 93 个冲突条码。GEO metadata 给部分冲突细胞加了一个额外的 `1`（例如 `...-11`）。脚本先按“条件 + 原始条码”还原，再用 `library|barcode` 作为唯一 cell id；不要直接把五个矩阵按 barcode 横向拼接。
2. **使用 GEO 的 `multiplets` 字段。** 只把 `singlet` 用于主分析；不另做双细胞/环境 RNA 过滤。`singlet` 中 6 个批次2细胞没有 `cell` 注释。`cell` / `cell.type` 是作者提供的注释，本稿不重新注释。
3. **两套单细胞数不混用。** 论文正文的 demuxlet singlet 数与 GEO metadata 的 `multiplets` 字段略有差别。本稿用后者的口径：批次2 24,679 个 singlet，批次1 11,819 个 singlet（11,722 个有供者和细胞类型均可用的标签）。正文表格中的 5,047 是批次1有标签的 CD4 T 单细胞。
4. **分析限定于 CD4 T 与 CD14⁺ 单核细胞**，以避开细胞类型组成的混淆；队列的 pseudobulk 是先把原始 UMI 按“供者×条件×细胞类型”求和，再取 $\log_2[(K+0.5)/(N+1)\times10^6]$，不是先对每个细胞的 log 表达求平均。
5. **批次1的批次模型**：仅用 CD4 T，16 个供者×批次组均值。公式 `log2CPM ~ donor(固定) + batch(固定)`；检验是 batch 的 2 个自由度的 F 检验，BH 只在 5,473 个 mean CPM>10 的基因上算。结果 3 个 FDR<0.05。只有 16 组，残差 df=6；不能检验供者×批次交互，也不能把“批次相关”直接等同于“纯技术效应”。
6. **批次2的处理与文库无法分离**。未刺激全部来自 10x 文库 2.1，刺激全部来自 2.2；配对设计消掉供者主效应，却不能消掉处理—文库共线。表 G12-2 的 4 个 ISG 是预先选定的候选标志物，其 p 值是配对 t 检验的描述，不作全转录组发现声明。全基因结果（6,000 个 gene、1,167 个 BH-FDR<0.05）同样是**条件 + 文库**的联合对比。
7. **未做下游细胞类型重注释、RNA velocity/pseudotime、差异丰度正式检验、基因集富集或临床预测**。因此不报告这些方向的结论。

## 四、`data/` 文件与列定义

| 文件 | 形状/规模 | 关键列与含义 |
|---|---:|---|
| `summary.json` | 标量 JSON | 批次2 headline：液滴/单细胞数、CD4/CD14 单细胞数、4 个 ISG 的均值、Δ、CI、p；`cd4_de_FDR05=1167` 是 6,000 个检验基因中的数。 |
| `batch1_summary.json` | 标量 JSON | 批次1模型：rank=10、10列、残差df=6；去掉C rank=8、9列、df=0；3 个基因 FDR<0.05。 |
| `batch1_cell_metadata_qc.csv` | 14,030 行 | `batch` A/B/C、`cell.type`、`ind`（供者）、`multiplets`、`library_size`、`genes_detected`、`cell_id=library\|barcode`。 |
| `batch2_cell_metadata_qc.csv` | 29,065 行 | `stim` ctrl/stim、`cell`、`ind`、`multiplets`、`library_size`、`genes_detected`、`cell_id=stim\|barcode`。 |
| `batch1_cd4_pseudobulk_lcpm_expressed.csv.gz` | 16 行 × 5,473 基因（宽表） | `donor,batch,n_cells` + gene symbols；数值为 log2CPM，已限制平均 CPM>10。用于批次模型、PCA 与图 D。 |
| `batch1_cd4_batch_tests.csv` | 32,738 行 | `symbol,ens,meanCPM,batchA_vsC_log2FC,batchB_vsC_log2FC,F,p,q,keep`；只对 `keep=True` 的 5,473 个基因计算 q；其余 q 为 NaN。 |
| `batch1_cd4_donor_adjusted_pca.csv` | 16 行 | `donor,batch,n_cells,pc1,pc2,zpc1,zpc2`：对 donor(固定效应)的残差做 SVD 后坐标（`z` 为再按基因标准化的 PCA）。**仅探索性**，不要过度解读分组分离。 |
| `batch1_composition_counts.csv` | 8 供×3 批×8 类型 | `donor,batch,cell.type,n`。 |
| `batch1_composition_fractions.csv` | 供者×批次 | 每行比例之和为1（由该组单细胞数算出）。 |
| `batch2_CD4_T_cells_pseudobulk_lcpm.csv.gz` | 16 行 × 35,635 基因（宽表） | `donor,stim,n_cells` + genes；用于 ISG 与全基因配对分析。 |
| `batch2_CD14plus_Monocytes_pseudobulk_lcpm.csv.gz` | 16 行 × 35,635 基因 | 同上，CD14⁺ 单核细胞。 |
| `batch2_cd4_donor_paired_de.csv.gz` | 35,635 行 | 8 个供者配对 t 检验：`mean_log2FC, sd_log2FC, t, p, q, meanCPM, keep`；`q` 只在 `keep=True`（mean CPM>10）时计算。 |
| `batch2_composition_by_donor_condition.csv` | 16 行 | `ind,stim` + 8 个细胞类型比例（来自 singlet，已去除无标签细胞）。 |
| `batch2_composition_paired_stats.csv` | 8 行 | 每个细胞类型的 ctrl/stim 均值、配对差、SD、**未做多重校正**的配对 t p。仅供探索；本稿未把其小差异当成生物结论。 |

坐标与单位：所有表达量均为 log2CPM（除标注 log1p 的细胞级检查外）；`Δ=stim−ctrl`；CI 为配对 t 的 95% 双侧 CI。数据中的所有 p 值都是**在模型/正态和可加假设下的描述/推断**，不替代独立重复验证。

## 五、命令行的最小核查

```bash
python - <<'PY'
import json
s=json.load(open('code/ch12_case/data/summary.json')); b=json.load(open('code/ch12_case/data/batch1_summary.json'))
print(s['cd4_singlets'], s['cd4_donors'])                # 10389 8
print(round(s['ISG15_CD4 T cells_diff'],2))             # 4.96
print(s['ISG15_CD4 T cells_p'])                         # 1.67e-07
print(b['batch1_design_rank'], b['batch1_residual_df'])  # 10 6
print(b['batch1_without_C_rank'], b['batch1_without_C_residual_df']) # 8 0
print(b['batch1_FDR05'])                                # 3
PY
```

## 六、可复现脚本与图

`g12_case_analysis.py` 的 docstring 说明了输入文件布局与输出路径；它只读取 GEO 原始计数矩阵与 metadata，并重建 `data/` 中的小型汇总表。`figures/` 中保留了由同一结果表绘制的最终 SVG/PNG 图，随本目录交付的版本未包含单独的重绘脚本。知识图谱另由手工可编辑 SVG 文件给出，不是由脚本自动生成的不可编辑光栅图。
