"""空间采样教学模拟。运行 python code/ch12_exercises/spatial_grid.py 16 65 65
三个参数依次为网格边长、A捕获百分比、B捕获百分比。标准输出为 CSV。
"""
import argparse
import csv
import sys


def simulate(side=16, efficiency_a=65, efficiency_b=65):
    """与网页相同的固定种子和遍历顺序，两个批次对同一组织独立抽样。"""
    seed = 61
    n = 128 // side
    bins = [[0, 0, 0] for _ in range(n * n)]
    probabilities = [efficiency_a / 100, efficiency_b / 100]
    for y in range(16):
        for x in range(16):
            high = (x-6)**2 + (y-7)**2 < 24 or (x-12)**2 + (y-11)**2 < 6
            cell = bins[(y * 8 // side) * n + x * 8 // side]
            cell[0] |= 2 if high else 1
            for _ in range(20 if high else 2):
                for batch, probability in enumerate(probabilities, 1):
                    seed = (1664525 * seed + 1013904223) % (2**32)
                    cell[batch] += int(seed / 2**32 < probability)
    for i, (types, a, b) in enumerate(bins):
        yield [i // n + 1, i % n + 1, side, efficiency_a, efficiency_b, int(types == 3), a, b]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("side", type=int, choices=[8, 16, 32, 64], nargs="?", default=16)
    parser.add_argument("efficiency_a", type=int, choices=range(10, 101, 5), nargs="?", default=65)
    parser.add_argument("efficiency_b", type=int, choices=range(10, 101, 5), nargs="?", default=65)
    args = parser.parse_args()
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow("row,col,side_um,eff_A_pct,eff_B_pct,mixed,A,B".split(","))
    out.writerows(simulate(args.side, args.efficiency_a, args.efficiency_b))
