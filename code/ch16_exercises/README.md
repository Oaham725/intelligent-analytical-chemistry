# 第16章复现说明

从仓库根目录或分栏包 04-Python与数据 目录执行。需要 Python 3.10 以上。运行目录需可写。

~~~sh
python -m pip install -r code/ch16_exercises/requirements.txt
python code/ch16_exercises/test_ch16.py
python code/ch16.py code/ch16_exercises/pass.csv
python code/ch16_exercises/ei_case.py
~~~

## 八组模拟记录

第三条命令会提示先查看 calibration.png。确认后输入 y，暂缓请输入 n。报告保存在 CSV 旁新建的 ch16_ 目录。下表为实际程序运行，人工答复由测试模拟，manual_hold 输入 n，其余若提示则输入 y。暂停退出码为 1。时间和目录名称每次变化，比较 status、result、diagnostic 和 log。examples 目录按样本名存放本次运行原件。输入校验失败时没有图。

|输入|状态|原因|正式结果|
|---|---|---|---|
| volume_ok.csv | 通过 | 重建 D = 5，人工确认 | 25.0 mg/L |
| volume_error.csv | 暂停 | 稀释倍数与原始体积不符 | null |
| limit.csv | 通过 | 人工确认（模拟输入） | {'original_mg_L': 25.0} |
| manual_hold.csv | 暂停 | 待人工核验 | null |
| missing_D.csv | 暂停 | U1 缺失或无效的 D | null |
| pass.csv | 通过 | 人工确认（模拟输入） | {'original_mg_L': 25.0} |
| qc_fail.csv | 暂停 | 质控偏差超过 ±5% | null |
| range_fail.csv | 暂停 | 超出教学校准范围 | null |

## 自动检查的边界

固定 A = 0.520，D = 5，单纯反算在 pass 和 qc_fail 都给出 25 mg/L。加入独立质控后，后者偏差为 +12.5%，正式结果为空。manual_hold 的自动检查通过但人工暂停，体现第三道检查的差别。在七列表头后追加 aliquot_mL 和 final_mL，样品行填写移取与定容体积（mL），其余行两列留空。对照 volume_ok.csv 与 volume_error.csv。移取 2.00 mL、定容至 10.00 mL，重建 D = 5。若误录为 50，两种算法都会算出 250 mg/L，但体积核验会暂停签发。七列表仍需人工核对原始记录。

依次选择质控吸光度 0.3999、0.4000、0.4400 和 0.4401，对应偏差 −5.025%、−5.000%、+5.000% 和 +5.025%。按未舍入值判断，只有中间两项可进入人工审核。课堂程序采用固定工具计划，不与实际仪器连接。

## 公开实测谱

最后一条命令只用标准库。与 examples/library.csv 对照，六次自匹配均应为 1，移除本条后所有查询均应暂停。这里已知正确结构不在库中，hold 是教学策略，不是程序学会识别未知物。每种异构体只有一条记录，不能据此估计真实识别率。原始编号、许可和校验值见 [来源清单](massbank/README.md)。
