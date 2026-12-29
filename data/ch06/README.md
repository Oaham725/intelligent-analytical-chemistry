# 第6章数据说明

| 文件 | 内容 | 来源 |
|---|---|---|
| `delaney-processed.csv` | ESOL 水溶解度，1128 条，随本仓库提供 | DeepChem 公开数据文件 <https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/delaney-processed.csv>；原始研究是 Delaney, *J. Chem. Inf. Comput. Sci.* **44**, 1000–1005 (2004)，<https://doi.org/10.1021/ci034243x> |
| `isomer_panel.csv` | 小例子用的 12 个分子：C₄H₁₀O 的 8 个异构体、顺/反-1,2-二氯乙烯、癸烷和十二烷，附正常沸点 | 沸点取自 PubChem 和 NIST Chemistry WebBook；不同来源的数值可以相差 1 °C 左右 |
| `phenol_pka.csv` | 苯酚和 7 个间位、对位取代苯酚的 pKa，以及取代基常数 σ 和 σ⁻ | pKa 取自 PubChem（水溶液，部分记录明确为 25 °C，对甲氧基苯酚为 23 °C）；普通硝基 σ 见表 I 第 32 项，σₚ⁻=1.27 见表 V 第 15 项，取自 Hansch、Leo、Taft, *Chem. Rev.* **91**, 165–195 (1991) |
| `problem_card.md` | 综合案例两个实验的问题卡 | 本章 |
| `data_dictionary.csv` | 各数据文件和主要结果文件的字段说明 | 本章 |

## 校验

`delaney-processed.csv` 的 SHA256 是 `8c06a76f0c6487d29ab0f903e6a7a7139f189ab3c1178f159c8be8964602f189`。`code/ch06.py` 运行时会计算输入文件的哈希并写入 `provenance.json`；哈希不符时，结果里不会把输入标成 ESOL。

## 使用上的限制

- ESOL 文件里的 `ESOL predicted log solubility in mols per litre` 一列是原论文模型的预测值。本章代码不把它用作特征或标签。
- ESOL 没有逐条给出温度、pH、晶型和测量方法，所以本章不做条件外推，也不把预测误差解释成机理。
- 文件按规范 SMILES 计有 1117 个不同分子，11 个分子各有两条记录。重复记录保留，划分时同一分子留在同一侧。
- ESOL 原表随本仓库提供，取自 DeepChem 的公开数据文件（该代码库为 MIT 许可），字节未改，可按上方哈希核验；原始研究为 Delaney (2004)。如课程方认为不宜随仓库收录，删除本目录的 `delaney-processed.csv` 并用 `--data` 指向本地同一文件即可，结果不变。不要用表格软件另存；Windows 环境检出时请保持 LF 换行（若被转为 CRLF 会导致 SHA256 校验不一致）。
- CMRT 原始数据仅置于本地缓存。脚本固定版本并校验哈希，不提交缓存、逐行数据或本地路径。实验二的配对口径见[结果](#/resources/annual/2026-2027/results/ch06/cmrt/README)。

## 苯酚电离数据的追溯

按 CSV 行序给出 PubChem 记录。不同来源的测量条件可能不同，不能视为同批精密测定。

[苯酚，CID 996](https://pubchem.ncbi.nlm.nih.gov/compound/996)、[对甲酚，CID 2879](https://pubchem.ncbi.nlm.nih.gov/compound/2879)、[间甲酚，CID 342](https://pubchem.ncbi.nlm.nih.gov/compound/342)、[对甲氧基苯酚（23 °C），CID 9015](https://pubchem.ncbi.nlm.nih.gov/compound/9015)、[对氯苯酚，CID 4684](https://pubchem.ncbi.nlm.nih.gov/compound/4684)、[间氯苯酚，CID 7933](https://pubchem.ncbi.nlm.nih.gov/compound/7933)、[间硝基苯酚，CID 11137](https://pubchem.ncbi.nlm.nih.gov/compound/11137)、[对硝基苯酚，CID 980](https://pubchem.ncbi.nlm.nih.gov/compound/980)。
