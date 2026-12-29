# 数据署名与许可

基础模块四条、扩展模块合计七条原始公开EI谱源自 MassBank-data 2025.05.1（获取日2026-10-16）。每条原始记录内均保留 `LICENSE: CC BY-NC-SA`，原记录未标许可版本。请遵守署名、非商业和相同方式共享条件；没有把这些数据重新许可为CC0。各原始URL与文件SHA-256在 `data/source_manifest.json`。

- MSBNK-Fac_Eng_Univ_Tokyo-JP000961，ETHYLBENZENE，KOGA M, UNIV. OF OCCUPATIONAL AND ENVIRONMENTAL HEALTH。
- MSBNK-Fac_Eng_Univ_Tokyo-JP000207，ORTHO XYLENE，TAJIMA S, GUNMA COLLEGE OF TECHNOLOGY。
- MSBNK-Fac_Eng_Univ_Tokyo-JP000208，META XYLENE，TAJIMA S, GUNMA COLLEGE OF TECHNOLOGY。
- MSBNK-Fac_Eng_Univ_Tokyo-JP000209，PARA XYLENE，TAJIMA S, GUNMA COLLEGE OF TECHNOLOGY。

扩展模块另新增：

- MSBNK-Fac_Eng_Univ_Tokyo-JP002103，BENZENE，TAJIMA S, GUNMA COLLEGE OF TECHNOLOGY。
- MSBNK-Fac_Eng_Univ_Tokyo-JP004693，TOLUENE，MASS SPECTROSCOPY SOC. OF JAPAN (MSSJ)。
- MSBNK-Fac_Eng_Univ_Tokyo-JP001537，ISOPROPYLBENZENE，YAMAMOTO M, DEP. CHEMISTRY, FAC. SCIENCE, NARA WOMEN'S UNIV.。

扩展模块七条完整来源与SHA-256另见`data/extended_source_manifest.json`；同样保留CC BY-NC-SA。

固定发布版：[MassBank-data 2025.05.1](https://github.com/MassBank/MassBank-data/tree/2025.05.1/Fac_Eng_Univ_Tokyo)。

`data/raw/*.txt` 是原始记录，未编辑。`references.json`与`reference_mirror.svg/png`仅作字段提取及图形展示；`queries.json`按README明确的m/z与离子强度规则生成模拟谱。所有此类派生数据及图保留上述原始署名与CC BY-NC-SA许可。所有模拟RT、RI和手工构造向量均在README和JSON注明“教学模拟”，不属于新实验测量结果。

本次编写的分析代码与正文没有借此对第三方数据获得额外权利；本包不作覆盖第三方记录的统一许可声明。


## 结构到 EI 谱的机器学习实验

`ai_ei` 增加 40 条同版原始记录，与上述 7 条共 47 条。原始文件保留署名与 CC BY-NC-SA 标识。作者、仪器、结构标识、能量、网址和哈希见 [selection.csv](./ai_ei/selection.csv)，其中标为 exclude 的 13 条只保留筛选元数据。取原峰表强度、归一化、拟合、对照和绘图产生的派生谱表、分数与图 11 沿用 CC BY-NC-SA。记录筛选和归档日期为 2026-12-17。
