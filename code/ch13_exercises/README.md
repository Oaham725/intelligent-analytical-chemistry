# G13 离线规则练习

双击 ir-raman.html 后使用现代浏览器。八项条件为输入，策略和验证要求为输出。无需安装依赖。按钮提供四个教学场景，不包含实验数据。请保留仓库结构以显示 SVG。

谱标题核查另需 Python 3.10 或更新版本和 openpyxl 3.1.5。解压 [Zenodo 食用油存档](https://doi.org/10.5281/zenodo.14651816)，从仓库根目录执行 `python code/ch13_exercises/audit_olive.py Data_set_FTIR_Raman`。预期分类和定量谱标题的精确交集数分别为 0 和 2。

## 复核步骤

- 在仓库根目录运行 `node code/ch13_exercises/check_rules.cjs`。需要 Node.js 22 或更新版本，无需安装其他包。脚本通过最小页面接口测试四个按钮、两次条件切换及八个选择框的 512 种组合。两项测试都应通过。该检查只检验规则及事件处理，不能评价光谱模型性能或替代浏览器排版检查。
- 先核对原始压缩包的 MD5 为 `eee4f5dffeb5b8c54193e17b994efac4`。存档页面说明为 CSV，实际解压为 FTIR、Raman 两个目录中的四个 XLSX 文件。可用 `python -m pip install openpyxl==3.1.5` 安装读取依赖。命令中的最后一个参数可换成实际解压路径。
- 核查脚本仅读取首张表第一列，跳过表头与空值，去除首尾空白。分类任务的 FTIR 与 Raman 非空记录数分别为 438、144，定量任务分别为 81、30。完整标题相同不保证物理样本或分样条件一致。
