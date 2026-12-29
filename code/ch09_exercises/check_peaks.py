# G09 | Python 3，无第三方依赖
"""运行 python check_peaks.py [raman_demo.csv 的路径]。默认从脚本同目录读取。"""
import csv
import sys
from pathlib import Path
from statistics import mean, median
from collections import defaultdict

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("raman_demo.csv")
groups = defaultdict(list)
with path.open(encoding="utf-8-sig", newline="") as stream:
    for row in csv.DictReader(stream):
        if row["label"].split()[0] == "PS":
            groups[row["instrument"]].append(row)
if not groups:
    raise ValueError("未找到 PS 光谱")
for inst, rows in sorted(groups.items()):
    print(inst, len(rows), end="  ")
    for center in (1001, 1031):
        # 两个参考峰相隔 30，左右各取 14，避开公共中点。
        xs = range(center - 14, center + 15)
        tops = [max(xs, key=lambda x: float(row[str(x)])) for row in rows]
        avg_top = max(xs, key=lambda x: mean(float(r[str(x)]) for r in rows))
        print(f"{center}: median={median(tops):g}, avg_spectrum={avg_top}", end="  ")
    print()
