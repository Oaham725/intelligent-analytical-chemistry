# 第6章代码：分子表示与结构—性质关系

对应章节正文的“本章综合案例”和“代码实践”。全部命令从仓库根目录运行。

## 安装与运行

ESOL 原表已随仓库提供（说明与校验值见 `data/ch06/README.md`）。下列命令使用同一虚拟环境（macOS/Linux）。Windows PowerShell 可用 `py -3.11 -m venv .venv-ch06` 创建环境，定义 `$PY='.venv-ch06\Scripts\python.exe'`，后续以 `& $PY` 调用。

```sh
python3.11 -m venv .venv-ch06
PY=.venv-ch06/bin/python
"$PY" -m pip install -r code/ch06_exercises/requirements.txt
"$PY" code/ch06_exercises/test_ch06.py -v
"$PY" code/ch06_exercises/01_small_cases.py
"$PY" code/ch06.py --jobs 1
# 选做。先将已校验的 All_column_charity.csv 放进缓存目录，缺少文件时脚本将尝试联网。
"$PY" code/ch06_exercises/02_cmrt_chirality.py --cache local-ch06/cmrt --jobs 3
"$PY" code/ch06_exercises/export_lab_data.py
node --test tests/textbook.test.cjs tests/ch06.test.cjs
mkdir -p local-ch06
node tests/ch06-browser.cjs > local-ch06/check.html
```

生成浏览器测试页前须创建 local-ch06 目录。在独立浏览器配置中打开 check.html，页面自动操作控件并重置测试进度，应显示 PASS。若不运行选做实验，导出脚本可复用随附汇总；缺少完整色谱文件时提供定性练习。实验结果根目录为 `resources/annual/2026-2027/results/ch06/`。

结果是在 Python 3.11.17、RDKit 2026.09.1、scikit-learn 1.9.1、NumPy 2.4.6、pandas 3.0.6、Matplotlib 3.11.2 下生成的，版本固定在 `requirements.txt` 里。版本变化可能影响分子标准化、划分与分数，需重新核对。

## 每个文件做什么

| 文件 | 内容 | 输出 |
|---|---|---|
| `../ch06.py` | 实验一。读 ESOL 数据，计算描述符、指纹、二维图和构象；按分子身份随机留出和按骨架留出各 30 次；5 个模型（均值基线，描述符或 Morgan 指纹 × Ridge 或随机森林）；输出指标、分层汇总、相似度分箱、失败样本和三张图 | `resources/annual/2026-2027/results/ch06/esol/`，`assets/ch06/fig-esol-*.svg` |
| `test_ch06.py` | 12 项单元检查 | 终端 |
| `01_small_cases.py` | 正文 6.2–6.6 的小例子，每组都带断言 | `results/ch06/small_cases.json`，`assets/ch06/fig-hammett.svg` |
| `02_cmrt_chirality.py` | 实验二（选做）。下载手性色谱数据并校验，审计数据，在两根色谱柱上比较 4 种划分和 4 种输入 | `results/ch06/cmrt/`，`assets/ch06/fig-cmrt-splits.svg` |
| `export_lab_data.py` | 把汇总结果写成互动模块读取的数据 | `assets/js/ch06-lab-data.js` |

`ch06.py` 的常用参数：`--repeats 3` 只做 3 次划分（用于快速试跑和思考题 6）；`--output` 和 `--figures` 改输出位置，`--figures none` 不画图；`--data` 换输入文件，文件需含 `Compound ID`、`smiles`、`measured log solubility in mols per litre` 三列；`--jobs` 设随机森林的线程数，并行归约可能引入末位差异。

## 原教学框架的三个 TODO 在哪里

| TODO | 实现位置 |
|---|---|
| 用开放数据替换合成输入，对象具有分子式、SMILES、指纹、二维图和构象 | `ch06.py` 的 `load_data`、`representation_examples` |
| 按骨架而非随机分子留出测试集，并与随机划分对照 | `ch06.py` 的 `make_splits`、`evaluate`、`summarize` |
| 找出异构体混淆、指纹碰撞和表示域外分子 | `ch06.py` 的 `representation_examples`、`domain_tables`、失败样本；`01_small_cases.py` |

## 预期现象

- 单元检查 12 项全部通过。
- 小例子：C₄H₁₀O 的 8 个异构体，分子式给出 1 种取值，4 个基础描述符给出 2 种，含手性的 Morgan 指纹给出 8 种；癸烷与十二烷在半径 1–3 位型指纹相同；十氢萘与联环戊烷 6 轮颜色细化统计相同；用 S=O 表示的甲基苯基亚砜的一对镜像在含手性的 Morgan 指纹下仍然相同。
- 实验一：描述符模型在两种划分下都优于 Morgan 指纹模型；骨架划分的测试集在 80 到 455 条之间变动，其中 10 次含大骨架组。
- 实验二：比较手性指纹在四种划分下的折外 R²；按来源留出时顺序得分接近 0.5。

## 数据与限制

- ESOL 原表随仓库提供（来源和校验值见 `data/ch06/README.md`），逐行预测与诊断明细仅在本地保存。原表没有逐条记录温度、pH 和晶型。
- 手性色谱数据未确认再分发许可，原始 CSV 不进入本仓库。`02_cmrt_chirality.py` 把它下载到系统临时目录（可用 `--cache` 指定），只把统计结果写进 `results/ch06/cmrt/`。
- 超参数是事先固定的，没有调优。两个实验比较的是表示和划分方式的影响，不代表各方法能达到的最好成绩。
- 构象由 ETKDG 生成、UFF 优化，只用于演示，没有用于建模。
