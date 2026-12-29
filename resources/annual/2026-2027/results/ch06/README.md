# 第6章代码运行结果（2026–2027 学年）

这里保存第6章配套代码的输出。本章主要计算结果的出处见下表，外部研究数字见各引文。本页为索引，脚本重建两个子目录和小例子。ESOL 原表随仓库提供，逐行预测等明细仅本地保留，公开目录含汇总表。下表标注“仅本地生成”的文件不随仓库分发，按“运行环境”一节重跑即可得到。

| 目录或文件 | 生成它的脚本 | 内容 |
|---|---|---|
| <a href="#/resources/annual/2026-2027/results/ch06/esol/README">esol/</a> | `code/ch06.py` | 实验一：ESOL 水溶解度。30 次随机留出和 30 次骨架留出，5 个模型 |
| <a href="#/resources/annual/2026-2027/results/ch06/cmrt/README">cmrt/</a> | `code/ch06_exercises/02_cmrt_chirality.py` | 实验二（选做）：手性色谱保留时间。只有统计结果，不含原始数据 |
| `small_cases.json` | `code/ch06_exercises/01_small_cases.py` | 正文 6.2–6.6 的小例子 |

## 正文数字的出处

| 正文位置 | 数字 | 出处 |
|---|---|---|
| 图 6-2、6.2.5 | ρ = 2.564 和 2.060，b = 0.180 和 0.153，R² = 0.887 和 0.979 | `small_cases.json` 的 `hammett` |
| 表 6-2 | C₄H₁₀O 异构体在各表示下的取值数 | `small_cases.json` 的 `isomer_panel` |
| 6.4.4、6.4.5、表 6-3 | 各对分子的 Tanimoto 系数；布洛芬的折叠 | `small_cases.json` 的 `stereo_and_counts`、`chirality_visibility`、`folding` |
| 6.4.5 | ESOL 上的位折叠和整条指纹相同的结构对 | `esol/fingerprint_summary.csv` |
| 6.4.5 | 手性色谱数据里镜像对指纹相同的比例 | `cmrt/audit.json` 的 `chiral_morgan_on_mirror_pairs` |
| 6.5.3、图 6-4 | 十氢萘与联环戊烷 | `small_cases.json` 的 `wl_pair` |
| 6.6.1、6.6.3 | 18 个构象的收敛情况和刚体变换检查 | `esol/conformer_diagnostics.csv`（仅本地生成，不随仓库分发） |
| 6.6.2、图 6-5 | 镜像前后的距离矩阵和带符号体积 | `small_cases.json` 的 `mirror_geometry` |
| 6.7.2、图 6-6、表 6-6 | 30 次划分的 RMSE；按大骨架组分层 | `esol/metrics.csv`、`esol/metrics_summary.csv`、`esol/scaffold_stratified_summary.csv` |
| 6.7.3 | 最近邻相似度；无环分子上的误差；失败样本 | `esol/metrics.csv`、`esol/subset_metrics.csv`、`esol/failure_samples.csv`（后者仅本地生成，不随仓库分发） |
| 6.7.4、图 6-7 | 相似度分箱误差；阈值两侧的比较 | `esol/domain_bins.csv`、`esol/domain_threshold.csv` |
| 综合案例实验一 | 两两比较的胜出次数 | `esol/paired_wins.csv` |
| 综合案例实验二、表 6-7、图 6-9 | 数据审计；各划分下的 R² 和洗脱顺序得分 | `cmrt/audit.json`、`cmrt/summary.csv` |

## 运行环境

Python 3.11.17，RDKit 2026.09.1，scikit-learn 1.9.1，NumPy 2.4.6，pandas 3.0.6，Matplotlib 3.11.2。实验一的版本和参数记录在 `esol/provenance.json`。

## 已知限制

- 超参数事先固定，没有调优。
- 30 次重复汇总反映划分和模型拟合的波动，不是独立外部验证。
- 实验二的数据来自文献整理，全柱 254 个多来源匹配组中有 54 个组出现顺序冲突；只在两根色谱柱上建模。
- 小例子里的沸点和 pKa 是文献值，来源见 `data/ch06/README.md`。
