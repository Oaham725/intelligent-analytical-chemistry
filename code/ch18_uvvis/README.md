# G18 结晶紫自动化 UV–Vis 虚拟实验与复现指南

<a href="../../docs/ch18-uvvis.md" data-g18-site-href="#/docs/ch18-uvvis">实验原理</a> · <a href="../../assets/labs/g18/index.html" data-g18-site-href="./assets/labs/g18/index.html" target="_blank" rel="noopener">离线实验 HTML</a> · <a href="data/README.md" data-g18-site-href="#/code/ch18_uvvis/data/README">数据字典</a>

在课程页面直接打开交互实验，或下载 `assets/labs/g18/index.html` 本地运行。默认截止时刻为 290 s，允许最大加液量为 0.60 mL；点击「运行自动实验」可动态绘制轨迹、切换观测量并导出测量与事件 CSV。

## 命令行复现与自动校验

运行环境要求 Node.js 18 及以上（仅使用内置模块，无需安装额外依赖）。在仓库根目录执行：

```bash
node code/ch18_uvvis/reproduce.cjs ./g18-reproduced
```

脚本采用固定随机种子，依次验证物料衡算守恒、泵回执同步与三类异常逻辑，并将校准数据、候选方案表、时间序列、终点对照与事件日志输出至 `./g18-reproduced/`（省略目录参数时覆盖写入 `code/ch18_uvvis/data/`）。

| 核查文件 | 预期基准结果 |
|---|---|
| `summary.json` | 90 s 选中指令 0.30 mL，回执 0.294 mL；自动加液 275 s 确认达标，无加液对照 415 s 确认达标。 |
| `endpoint-comparison.csv` | 同组读数下，未校正净吸光度判据于 260 s 确认，体积校正判据与状态估计器均于 275 s 确认。 |
| `events.csv` | 剂量上限 0.20 mL 触发 `no-feasible`；90 s 空白缺失触发 `bad-reading` 跳过加液；泵回执丢失触发 `receipt-lost` 并暂停终点判定。 |

## 网页端三步核验

1. 默认参数运行，核对 0.30 mL 指令、0.294 mL 回执与 275 s 终点确认。
2. 对比「空白扣除后的吸光度」与「结晶紫剩余量」视图，观察 90 s 加液瞬间的稀释跌落与物质的量连续性。
3. 切换「加液后泵回执丢失」，确认状态栏警示、事件日志记录及终点确认栏保持为空。
