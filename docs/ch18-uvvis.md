# 第 18 章案例：结晶紫褪色体系的 UV–Vis 世界模型与自动加液闭环

**G18 课程共建 · 2026–2027 学年**

> 本案例以结晶紫（CV⁺）碱性褪色反应为对象，通过物料衡算、反应动力学与 590 nm 吸光度观测构建简化世界模型，演示“状态估计—方案推演—加液执行—回执同步”的自动化实验闭环。

<a href="../assets/labs/g18/index.html" data-g18-site-href="./assets/labs/g18/index.html" target="_blank" rel="noopener">离线实验 HTML</a> · <a href="../code/ch18_uvvis/README.md" data-g18-site-href="#/code/ch18_uvvis/README">复现与验收</a> · <a href="../code/ch18_uvvis/data/README.md" data-g18-site-href="#/code/ch18_uvvis/data/README">数据字典</a> · <a href="../resources/annual/2026-2027/questions/README.md#ch18" data-g18-site-href="#/resources/annual/2026-2027/questions/README?id=ch18">G18 传承题</a>

## 1　90 s 时，泵应加多少碱液？

一批碱性结晶紫溶液已经反应了 90 s。控制目标是：在 290 s 前确认结晶紫剩余物质的量降至初始值的 20% 以下，同时尽可能少加碱液。决策时刻可获得的数据包括 590 nm 处的样品与参比空白吸光度、初始配液记录以及当前反应池体积。控制器需要据此回答两个耦合问题：池内当前还剩多少结晶紫？若此刻补加不同体积的碱液，反应将在何时到达终点？

结晶紫阳离子在碱性介质中转化为无色产物，常用 590 nm 处的吸光度追踪其动力学消耗 [1]。然而在变体积加液体系中，补加碱液不仅提高 $[\mathrm{OH^-}]$ 以加速反应，还会同时增大溶液体积，直接稀释结晶紫并拉低吸光度。**因此，反应终点必须以结晶紫剩余物质的量而非表观吸光度比例判定**——将仪器信号还原为化学物质的量，再结合操作引起的体积变化推演未来轨迹，是本案例的核心建模问题。

## 2　世界模型、化学数字孪生与闭环控制的分工

| 概念 | 在本体系中的职责 |
|---|---|
| 世界模型 | 刻画 $\mathrm{CV^+}$、$\mathrm{OH^-}$、溶液体积与吸光度之间的物理演化关系。模型受物料守恒与反应动力学约束，光学增益与速率常数由校准数据辨识，用于向前推演不同加液方案的浓度与信号轨迹。 |
| 化学数字孪生 | 将世界模型绑定到特定反应池、计量泵与 UV–Vis 光谱仪。随在线读数与泵执行回执持续同步内部状态，并在容积与读数校验通过后向执行器输出动作 [3,4]。 |
| 自动实验闭环 | 按“采集—估计—规划—执行—回执同步—终点确认”循环运行；当测量缺失或回执中断时主动暂停控制，防止失同步状态下的误动作。 |

在通用机器人领域，世界模型常在学习得到的高维潜空间中预测动作后果，例如 V-JEPA 2-AC 通过视频预训练与少量机械臂交互数据实现动作条件规划 [5]。而在机理相对明确的分析化学体系中，将状态与动作直接表达为物质的量、体积和加液量等物理量，可显式嵌入质量守恒与光学定律，更便于定量检验模型对外部干预的响应，也利于在数据有限时保持外推稳定性。

![结晶紫反应池、泵、光谱仪与数字端的闭环关系](../assets/graphs/ch18-uvvis-closed-loop.svg)

## 3　反应池的状态空间与观测模型

系统由带光路的搅拌反应池、计量加液泵和 590 nm UV–Vis 测量单元构成，样品通道与参比空白以同一时钟同步采样。数字端维护初始装液量、碱液储液浓度、批次标识及校准参数，并将体系拆分为以下物理量：

| 类别 | 变量 | 物理含义与获取方式 |
|---|---|---|
| 样品状态 | $n_{\mathrm{CV}},\ n_{\mathrm{OH}}$ | $\mathrm{CV^+}$ 由净吸光度与实时体积联合估计；$\mathrm{OH^-}$ 由初始投料、泵回执加液量与反应化学计量更新 |
| 设备状态 | $V$、泵状态、命令编号 | 由初始装液体积与各次泵实际输送回执累加得到 |
| 控制动作 | $\Delta V$（90 s 补加体积） | 由世界模型比较候选方案后选定，经控制器下发 |
| 仪器观测 | 样品读数 $y_t$、同刻空白 $z_t$ | 590 nm 吸光度（无量纲，记作 $A$） |
| 环境条件 | 温度 $T$ | 模型设定在恒温 294 K 下建立 |

本节模型基于四项明确物理近似：① 反应过程恒温（294 K），速率常数 $k_2$ 不随时间漂移；② 加液耗时远短于 5 s 采样间隔，按瞬时完全混合处理；③ 样品与空白通道共享漂移基线 $b_t$；④ 测量浓度处于比尔–朗伯线性区间，且体系内无竞争副反应。

### 3.1　反应动力学与变体积物料衡算

结晶紫碱性褪色反应可写为 $\mathrm{CV^+}+\mathrm{OH^-}\rightarrow\mathrm{CV{-}OH}$。在两次加液之间反应池体积 $V$ 恒定，设反应对 $\mathrm{CV^+}$ 和 $\mathrm{OH^-}$ 均为一级（过量碱下的拟一级测定可参见文献 [1]）。取 L、mol、s 为基本单位，批式反应池中的物料衡算方程为：

$$
\frac{\mathrm d n_{\mathrm{CV}}}{\mathrm d t}
=\frac{\mathrm d n_{\mathrm{OH}}}{\mathrm d t}
=-k_2\frac{n_{\mathrm{CV}}\,n_{\mathrm{OH}}}{V}.
$$

由化学计量关系，两次操作之间 $n_{\mathrm{OH}}-n_{\mathrm{CV}}$ 为不变量。虽然碱显著过量时各段可近似为 $k'=k_2[\mathrm{OH^-}]$ 的拟一级衰减，但数值实现中保留完整的二阶解析推进，以便在有限过量比与变体积条件下严格维持质量守恒。

执行一次实际输送体积为 $\Delta V$、碱液储液浓度为 $C_s$ 的加液动作后，瞬时混合近似下的状态跃迁为：

$$
V^+=V^-+\Delta V,\qquad
n_{\mathrm{OH}}^+=n_{\mathrm{OH}}^-+C_s\Delta V,\qquad
n_{\mathrm{CV}}^+=n_{\mathrm{CV}}^-.
$$

### 3.2　观测方程与稀释效应的分离

记光路增益为 $g=\varepsilon_{590}\ell$。在线性响应区间内，由比尔–朗伯定律 [2] 可得样品与空白通道的观测模型：

$$
y_t=g\,\frac{n_{\mathrm{CV},t}}{V_t}+b_t+\eta_t,\qquad
z_t=b_t+\xi_t,
$$

其中 $b_t$ 为两通道共有的基线漂移，$\eta_t$ 与 $\xi_t$ 为随机测量噪声，差值 $A_{\mathrm{net},t}=y_t-z_t$ 给出扣除基线后的净吸光度。加液瞬间 $n_{\mathrm{CV}}$ 保持连续而体积由 $V^-$ 增至 $V^+$，因此理想净吸光度会立即按 $V^-/V^+$ 发生阶跃下降，随后增高的 $[\mathrm{OH^-}]$ 才驱动 $n_{\mathrm{CV}}$ 加速消耗。若直接以“净吸光度降至初值的 20%”判定终点，就会把物理稀释误算作化学转化，导致终点判定提前。

## 4　校准、状态同步与受约束决策

算例设定初始装液 $V_0=3.00\text{ mL}$、$[\mathrm{CV^+}]_0=10.0\ \mu\text{mol}\cdot\text{L}^{-1}$、$[\mathrm{OH^-}]_0=10.0\text{ mmol}\cdot\text{L}^{-1}$，储液浓度 $C_s=0.100\text{ mol}\cdot\text{L}^{-1}$，反应池最大允许容积为 $3.60\text{ mL}$，采样间隔为 5 s。完整闭环由五个步骤组成：

1. **光学校准**：在 $0\text{–}10\ \mu\text{mol}\cdot\text{L}^{-1}$ 范围内取 6 个浓度水平、各重复 3 次，线性拟合净吸光度与浓度，得光学增益估计值 $\hat g=7.9829\times10^4\text{ L}\cdot\text{mol}^{-1}$。
2. **动力学校准**：在初始 $[\mathrm{OH^-}]$ 为 8、12、16、20、25 mM 的 5 条独立轨迹上拟合二阶速率常数，得 $\hat k_2=0.39785\text{ L}\cdot\text{mol}^{-1}\cdot\text{s}^{-1}$（RMSE = 0.00324）。后续闭环控制使用独立生成的测试轨迹。
3. **在线状态同步**：每 5 s 读取 $(y_t, z_t)$，反演光学观测物质的量 $n_{\mathrm{obs}}=V_t(y_t-z_t)/\hat g$，按 35% 模型预测与 65% 光学估计进行加权融合，并施加非负性与相邻两步间 $n_{\mathrm{CV}}$ 单调不增的物理约束；$n_{\mathrm{OH}}$ 则同步按物料账目与反应消耗量更新。
4. **保守方案筛选**：以 90 s 处的最新状态为起点，前向推演 0–0.60 mL（步长 0.10 mL）共 7 个候选剂量。为抵御动力学估计误差与泵输送负偏差，保守情景按拟合速率的 94% 与指令体积的 98% 计算达标时刻，并额外预留 10 s（两次连续采样）作为确认裕量。在满足容积上限与 290 s 截止约束的方案中，选取最小可行剂量。
5. **指令核对与异常处理**：控制指令携带唯一命令编号下发，数字端依据泵返回的实际输送体积与时间戳更新 $V$ 与物料账目。若决策时刻空白读数缺失，则放弃本次加液；若指令已发而泵回执丢失，则将体积状态置为“待核对”，并立即暂停后续控制与终点确认，避免用指令值替代未确认的实际体积。

为保证实验过程可追溯与可审计，闭环各环节需记录的结构化元数据如下：

| 闭环环节 | 建议记录字段 |
|---|---|
| 采集 | 批次号、仪器编号、时间戳、样品与空白吸光度、温度、校准版本 |
| 推演 | 决策时刻、当前状态估计、模型版本、候选剂量、预测达标时刻与约束校验结果 |
| 执行 | 命令编号、指令体积、设备状态、实际输送回执与执行时间戳 |
| 反馈 | 更新后的体积与浓度估计、连续达标采样时刻、异常中断原因 |

## 5　虚拟实验与反事实结果分析

<section class="interactive-lab" data-lab="ch18-uvvis-world-model"></section>

在默认截止时刻 290 s 下，0.20 mL 方案在保守预测中于 305.9 s 才首次触及阈值，无法留出 10 s 确认裕量；最小可行剂量为 **0.30 mL**（名义到阈值 263.2 s，保守到阈值 275.8 s）。泵实际回执为 **0.294 mL**，体系最终在 **275 s** 连续两次满足剩余量 $\le 20\%$ 的终点判据，较无加液参照提前 140 s。

| 关键指标 | 默认运行结果 |
|---|---:|
| 指令加液量 | 0.300 mL |
| 泵回执实际体积 | 0.294 mL |
| 更新后反应池体积 | 3.294 mL |
| 混合后 $[\mathrm{OH^-}]$ 估计值 | 18.03 mM |
| 加液前后瞬时 $n_{\mathrm{CV}}$ | 约 21.00 nmol（保持连续） |
| 理想净吸光度瞬时变化 | 0.5587 降至 0.5088（稀释因子 $3.000/3.294$） |
| 自动加液终点确认时刻 | 275 s |
| 无加液对照终点确认时刻 | 415 s |

![默认自动加液与无加液参照的剩余量轨迹](../assets/graphs/ch18-uvvis-result.svg)

通过交互界面可检验三类反事实与故障情景：

- **观测量切换**：在“净吸光度”视图中可见 90 s 处的稀释跌落；切换至“结晶紫剩余量”视图后，90 s 处物质的量保持连续，仅曲线斜率因 $[\mathrm{OH^-}]$ 升高而变陡。
- **动作约束收紧**：将允许最大加液量降至 0.20 mL，所有候选方案均不满足保守时限要求，系统输出“无可行方案”并保持纯监测运行（415 s 达标）。
- **传感器与执行器故障**：注入“决策时空白缺失”故障时，系统拒绝基于不可靠基线做决策并跳过加液；注入“泵回执丢失”故障时，系统进入体积待核对状态并冻结终点判定，直至人工或独立计量恢复状态同步。

### 5.1　忽略体积校正导致的终点偏差

取默认自动加液运行的同一组 5 s 采样数据，比较未校正净吸光度比例 $r_A(t)=A_{\mathrm{net}}(t)/A_{\mathrm{net}}(0)$ 与体积校正比例 $r_V(t)=r_A(t)\cdot V(t)/V(0)$ 在“连续两次 $\le 20\%$”规则下的判定结果：

| 终点判据 | 连续达标采样时刻 / s | 确认时刻 / s |
|---|---:|---:|
| 未校正净吸光度比例 $r_A$ | 255、260 | 260 |
| 体积校正比例 $r_V$ | 270、275 | 275 |
| 状态估计器输出的 $\mathrm{CV^+}$ 剩余比例 | 270、275 | 275 |

由于加液后稀释倍数为 $V/V_0=3.294/3.000=1.098$，当表观净吸光度降至初值的 20% 时，实际剩余物质的量比例仍高达 21.96%。受测量噪声影响，$r_V$ 在 260 s 虽单次低于 20%，但 265 s 回升至阈值之上，直至 270 s 与 275 s 才连续达标。忽略体积校正会使终点判断提前 **15 s**，且误差幅度随加液稀释比增大而进一步放大。完整对照表可由<a href="../code/ch18_uvvis/README.md" data-g18-site-href="#/code/ch18_uvvis/README">复现脚本</a>直接生成。

## 6　从简化模型走向实体自动化实验室

将上述闭环原型部署至真实反应平台时，主要误差源来自物理假设的偏离与软硬件异步，通常需按“离线校准—开环验证—影子运行—受限闭环”四阶段推进：

1. **硬件标定与模型边界检验**：在同一台 UV–Vis 仪器上使用稳定标准液核查线性动态范围与参比通道同步性，并在多个 $[\mathrm{OH^-}]$ 水平与独立批次下重新辨识 $k_2$ 与温度敏感性；同时独立称重标定计量泵的输送偏差与混合滞后时间。若混合时间与采样间隔相当，需将瞬时混合项替换为连续流量输入与混合动力学状态。
2. **留出轨迹的干预外推验证**：保留完整未参与参数拟合的加液实验轨迹，仅输入加液前的观测与实际加液量，检验模型对加液后整段吸光度轨迹 RMSE 及终点时刻误差的预测能力，并据此反推保守筛选中的速率与体积安全裕量。
3. **分阶段实体联调**：先以历史实测日志离线回放检验状态估计器；再将数字孪生接入在线数据流，在“只提建议不发指令”的影子模式下评估决策稳定性；最终通过带硬容积上限、超时锁死与命令—回执编号校验的设备接口实现闭环执行。

在方法扩展上，本案例的单次加液规划可自然推广为多步滚动的模型预测控制（MPC），即在每个采样周期仅执行首步动作并根据新观测重新规划 [10]；若初始动力学参数不确定度较大，则可引入主动学习或贝叶斯优化选择信息增益最高的加液探索条件。近年关于化学自动化数字孪生的工作正从单一反应池走向多设备协同与跨层次建模：MATTERIX 在统一仿真环境中耦合机械臂动作、液体处理、设备状态与近似反应动力学，用以在实体部署前筛查流程风险 [6,9]；Zhang 与 Lapkin 团队提出以知识图谱和本体组织化工机理模型与实验数据，解决跨模型复用难题 [7]；Satwekar 等人则展示了通过可互操作的过程分析技术（PAT）接口打通生物制造数字孪生与在线 MPC 的工程路径 [8]。

## 7　演示与复现步骤

1. 打开<a href="../assets/labs/g18/index.html" data-g18-site-href="./assets/labs/g18/index.html" target="_blank" rel="noopener">离线实验 HTML</a>（若在 GitHub 浏览，可下载后本地打开），以默认参数点击「运行自动实验」，核对 90 s 候选方案表、0.294 mL 泵回执与 275 s 确认时刻。
2. 在“结晶紫剩余量”与“空白扣除后的吸光度”之间切换，对比 90 s 加液瞬间两者的连续性差异。
3. 依次测试最大加液量 0.20 mL、决策时空白缺失与泵回执丢失三种条件，观察事件日志与状态机的暂停机制。
4. 在仓库根目录运行 `node code/ch18_uvvis/reproduce.cjs`（需 Node.js 18+），自动执行物料衡算与故障逻辑断言，并重新生成全部校准、决策、时序、终点对照与事件 CSV；若修改 `model.cjs`，可运行 `node code/ch18_uvvis/build-lab.cjs` 同步更新内嵌网页脚本。

## 参考文献

1. Sola Larrañaga, C. *et al.* [Active Learning of Physical Chemistry Principles through the One-Molecule Approach: Crystal Violet for Spectroscopy, Kinetics, and Protein Binding](https://doi.org/10.1021/acs.jchemed.6c00184). *Journal of Chemical Education* **103**, 5076–5084 (2026).
2. IUPAC. [Beer–Lambert Law](https://doi.org/10.1351/goldbook.B00626). *Compendium of Chemical Terminology*, 5th ed. (2025).
3. Kritzinger, W. *et al.* [Digital Twin in Manufacturing: A Categorical Literature Review and Classification](https://doi.org/10.1016/j.ifacol.2018.08.474). *IFAC-PapersOnLine* **51**, 1016–1022 (2018).
4. ISO. [ISO 23247-1:2021. Digital Twin Framework for Manufacturing — Part 1: Overview and General Principles](https://www.iso.org/standard/75066.html) (2021).
5. Assran, M. *et al.* [V-JEPA 2: Self-Supervised Video Models Enable Understanding, Prediction and Planning](https://arxiv.org/abs/2506.09985). *arXiv:2506.09985* (2025, 预印本).
6. Darvish, K. *et al.* [MATTERIX: Toward a Digital Twin for Robotics-Assisted Chemistry Laboratory Automation](https://doi.org/10.1038/s43588-025-00924-4). *Nature Computational Science* **6**, 67–82 (2026).
7. Zhang, S.; Zhang, J.; Lapkin, A. A. [A Knowledge Graph Framework for Digital Twins of Chemical Processes](https://doi.org/10.1038/s44286-026-00392-1). *Nature Chemical Engineering* **3**, 286–297 (2026).
8. Satwekar, A. *et al.* [Operationalizing Digital Twins in Biomanufacturing through Interoperable Process Analytical Technology](https://doi.org/10.1007/s00449-026-03369-9). *Bioprocess and Biosystems Engineering* **49**, 2061–2083 (2026).
9. Zhao, T.; Zeng, Y. [Digital Twins for Self-Driving Chemistry Laboratories](https://doi.org/10.1038/s43588-025-00908-4). *Nature Computational Science* **6**, 15–16 (2026, 研究评述).
10. Rawlings, J. B.; Mayne, D. Q.; Diehl, M. M. [Model Predictive Control: Theory, Computation, and Design](https://sites.engineering.ucsb.edu/~jbraw/mpc/index.html), 2nd paperback ed., Nob Hill Publishing (2020).
