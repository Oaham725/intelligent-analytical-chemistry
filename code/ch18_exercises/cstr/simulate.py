"""G18 • 连续搅拌釜的温度估计与滚动控制。仅用 Python 3.9+ 标准库。"""
import argparse
import csv
import itertools
import math
import sys

DT = 0.5  # min
STEPS = 40
LEVELS = (0.5, 0.75, 1.0, 1.25, 1.5)
TARGET = 50.0
Q = 0.04  # 每步温度预测的附加方差，°C²
FIELDS = ("min", "feed_C", "feed_mol_L", "c_mol_L", "fixed_C", "rolling_C",
          "sensor_C", "prior_C", "estimate_C", "gain", "u_fixed", "u_rolling")


def normals(seed):
    """与网页相同的 Park–Miller 序列和 Box–Muller 变换。"""
    def uniform():
        nonlocal seed
        seed = 16807 * seed % 2147483647
        return seed / 2147483647
    while True:
        yield math.sqrt(-2 * math.log(uniform())) * math.cos(2 * math.pi * uniform())


def step(c, temp, u, feed=50.0, cin=1.0):
    """前向欧拉法。两个平衡式都使用本步开始时的浓度。"""
    dc = 0.1 * (cin - c) - 0.1 * c
    dt = 0.1 * (feed - temp) + 2.0 * c - 0.05 * u * (temp - 30)
    return c + DT * dc, temp + DT * dt


def plan(c, estimate, previous, cin):
    """枚举 25 种两段冷却方案。规划器只知道当前浓度进料和名义进料温度。"""
    best_cost = math.inf
    best = None
    for first, second in itertools.product(LEVELS, repeat=2):
        conc, temp, last, cost = c, estimate, previous, 0.0
        for u in (first, first, second, second):
            conc, temp = step(conc, temp, u, cin=cin)
            cost += (temp - TARGET) ** 2 + 0.25 * (u - last) ** 2
            last = u
        if cost < best_cost - 1e-12:
            best_cost, best = cost, first
    return best


def update(prior, p, reading, variance):
    gain = p / (p + variance)
    return prior + gain * (reading - prior), (1 - gain) * p, gain


def simulate(delta=4.0, sigma=0.3, seed=18, enrichment=0.0):
    """行内记录本时刻的观测和下一区间的操作，末行没有新操作。"""
    if not (-6 <= delta <= 8 and 0 <= sigma <= 1.2 and 0 <= enrichment <= 0.5):
        raise ValueError("参数范围见 --help")
    if not isinstance(seed, int) or not 1 <= seed < 2147483647:
        raise ValueError("种子须为 1 至 2147483646 之间的整数")
    noise = normals(seed)
    c = 0.5
    fixed = rolling = estimate = prior = reading = TARGET
    # 已知稳态初值。固定方案在初始名义工况下规划，之后不再调整。
    baseline = last = plan(c, TARGET, 1.0, 1.0)
    p, gain = 0.0, None
    for i in range(STEPS + 1):
        pulse = 10 <= i < 30
        feed = TARGET + (delta if pulse else 0.0)
        cin = 1.0 + (enrichment if pulse else 0.0)
        u = plan(c, estimate, last, cin) if i < STEPS else None
        yield (i * DT, feed, cin, c, fixed, rolling, reading, prior, estimate,
               gain, baseline if i < STEPS else None, u)
        if i == STEPS:
            break
        # 未知的进料温升只作用于模拟装置，不进入预测器。
        _, fixed = step(c, fixed, baseline, feed, cin)
        _, prior = step(c, estimate, u, cin=cin)
        c, rolling = step(c, rolling, u, feed, cin)
        reading = rolling + sigma * next(noise)
        a = 1 - DT * (0.1 + 0.05 * u)
        estimate, p, gain = update(prior, a * a * p + Q, reading, sigma ** 2)
        last = u


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delta", type=float, default=4, help="进料温度变化 / °C，−6 至 8")
    parser.add_argument("--sigma", type=float, default=0.3, help="测温标准差 / °C，0 至 1.2")
    parser.add_argument("--seed", type=int, default=18)
    parser.add_argument("--enrichment", type=float, default=0, help="进料增浓 / mol L⁻¹，0 至 0.5")
    parser.add_argument("--csv", help="另存轨迹，新文件路径；传入 - 写到标准输出")
    args = parser.parse_args()
    try:
        rows = list(simulate(args.delta, args.sigma, args.seed, args.enrichment))
    except ValueError as error:
        parser.error(str(error))
    if args.csv:
        stream = sys.stdout if args.csv == "-" else open(args.csv, "x", encoding="utf-8", newline="")
        try:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(FIELDS)
            for row in rows:
                writer.writerow("" if x is None else f"{x:.8f}" for x in row)
        finally:
            if stream is not sys.stdout:
                stream.close()
    if args.csv != "-":
        for label, j in [("固定计划", 4), ("滚动控制", 5)]:
            peak = max(abs(r[j] - TARGET) for r in rows)
            mae = sum(abs(r[j] - TARGET) for r in rows[1:]) / STEPS
            print(f"{label}  最大绝对温差 {peak:.4f} °C   平均绝对温差 {mae:.4f} °C")
        print(f"20 min 末釜内浓度 {rows[-1][3]:.5f} mol/L   模拟时刻 {len(rows)} 个")


if __name__ == "__main__":
    main()
