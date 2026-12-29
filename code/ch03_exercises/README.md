# 第 3 章代码练习：小麦蛋白双通道示例

本目录在原有 `01_pca_svd.py`、`02_pcr_pls_nested_cv.py`、`03_applicability_domain.py` 之外新增 `04_wheat_pca_pls.py`，并保留原三份练习不动。正文对应的节为 3.4.2、3.5.2、3.5.3、3.8 及章末“代码实践”。

全部数据由教学公式和固定随机种子生成，不是实测小麦光谱。

## 运行

在仓库根目录执行：

```bash
python -m pip install -r code/ch03_exercises/requirements.txt
python code/ch03_exercises/04_wheat_pca_pls.py --out wheat_results
```

`--out` 指定输出目录，不存在时会自动创建。Windows PowerShell 中命令相同。

## 输出

| 文件 | 内容 |
|---|---|
| `scores.csv` | 四份校准样品的读数、得分与秩一重构 |
| `predictions.csv` | 四份测试样品在三种测量情形下、三个模型的预测 |
| `errors.csv` | PCR(1)、PCR(2)、PLS(1) 的 RMSEP 与 Bias（百分点） |
| `T1.csv` | T1 的 PC1 监控量 T²、Q 与 PLS 有符号误差 |
| `grouped_samples.csv` | 6 批 × 16 份 × 8 通道独立合成光谱 |
| `nested_cv.csv` | 按批次留出的嵌套交叉验证结果 |
| `grouped_rmse.svg` | 各留出批次的 MLR/PCR/PLS 误差柱状图 |
| `domain.csv` | 两种域外情形（高 T²、高 Q）及经验阈值 |
| `interpretation.txt` | 对上述结果的文字解释与边界说明 |

预期关键数值：PC1 解释 99.01% 方差；保留 PC1 后 S1、S2 都重构为 (0.20, 0.20)；读数重构 RMSE 为 0.020；反向偏移后 PCR(1) 与 PLS(1) 的 RMSEP 同为 0.50 个百分点，但 Bias 分别为 0.00 和 +0.50 个百分点。

## 自动检查

Python 自检：

```bash
python code/ch03_exercises/test_04_wheat_pca_pls.py -v
# 或
python -m unittest discover -s code/ch03_exercises -p "test_*.py" -v
```

需要 numpy 与 scikit-learn。`test_04_wheat_pca_pls.py` 会重新运行完整脚本并核对 CSV、T²/Q、嵌套分组和命令行输出。

## 网页实验与图表复核

使用 Node.js 22 或更高版本。在教材仓库根目录运行下列命令，第一条包含本章的活动、图表和接入测试。第二条在本机预览网页。

~~~bash
node --test tests/textbook.test.cjs
python -m http.server 8000 --bind 127.0.0.1
~~~

打开 [本机第三章](http://127.0.0.1:8000/#/docs/ch03.md)。依次在 3.4.3、3.5.3、3.7.1–3.7.3 和 3.8 节试用得分与载荷、PLS 方向、批次留出、置换、适用域和通道偏移实验。整站预览会加载 Docsify 与 KaTeX。单独下载[双通道滑块实验](../../assets/labs/ch03-wheat/index.html)后可以离线打开。

| 操作 | 预期结果 |
|---|---|
| 保留 PC1，比较 S1 与 S2 | 加回训练均值后两条光谱均为 (0.20, 0.20) |
| 反向偏移，切换 PCR(1) 和 PLS(1) | 两者 RMSEP 均为 0.50 个百分点，逐样品误差分别为正负交替和全部为正 |
| 对 T1 比较维护前后 | PC1 监控的 T² 保持 0.1875，Q 从 0.0002 降至 0，PLS 仍会高估 0.50 个百分点 |

### 复核数据来源

[逐样品参考表](data/predictions.csv) 来自双通道脚本。用新生成的同名文件核对各列，忽略 CSV 的字节顺序标记与换行差异。六批次扩展用外层留一批估计误差，在其余五批上做内层选择。三个模型共输出 18 行外层结果。模拟数据不用于复现 BA-PLS 论文的 394 份实测样品。

下列命令重新生成三幅 SVG 和前端所用数据，**会写入相应的源文件**，通常只需在修改教学参数后运行。数值库版本差异可能导致浮点数末位变化。

~~~bash
python code/ch03_exercises/build_figures.py
python code/ch03_exercises/build_labs_data.py
node --test tests/textbook.test.cjs
~~~
