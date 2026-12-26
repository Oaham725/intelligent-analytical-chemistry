"""第17章：合成教学数据上的连续分析决策（Python 标准库）。

运行：python code/ch17.py
可选：python code/ch17.py --train 6000 --eval 300 --out ch17_results
模型不是已建成的移液/光谱仪器，也不提供真实装置控制代码。
体积、时间与质量单位均为教学离散量；随机种子、转移和奖励在本文件公开。
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

ACTIONS = ("wait", "measure", "clean")
LIMIT = 10


class AnalysisEnv:
    """状态=(剩余样品份数, 质量分, 残留级别, 未稳定标志, 已用时间)。"""

    def __init__(self, seed: int, fault: bool = True):
        self.rng = random.Random(seed)
        self.fault = fault
        self.sample = 4
        self.quality = 0
        self.contamination = 1 + self.rng.randrange(2)
        self.unstable = 1
        self.time = 0
        self.reagent = 0
        self.violations = 0
        self.faults = 0

    def state(self):
        return (self.sample, min(3, self.quality), self.contamination,
                self.unstable, self.time)

    def valid(self):
        if self.quality >= 3 or self.time >= LIMIT or self.sample == 0:
            return ()
        choices = []
        if self.time + 1 <= LIMIT:
            choices.append("wait")
            if self.sample:
                choices.append("measure")
        if self.time + 2 <= LIMIT and self.contamination:
            choices.append("clean")
        return tuple(choices)

    def step(self, action: str):
        if action not in self.valid():
            self.violations += 1
            return self.state(), -8.0, True
        before = self.quality
        if action == "wait":
            self.time += 1
            self.unstable = 0
        elif action == "clean":
            self.time += 2
            self.reagent += 1
            self.contamination = 0
        else:
            self.time += 1
            self.sample -= 1
            # 读数失败对应一次已消耗的样品；禁止按超时回执盲目重测。
            failed = self.fault and self.rng.random() < 0.08
            self.faults += int(failed)
            gain = 0 if failed else max(0, 2 - self.contamination - self.unstable)
            self.quality = min(3, self.quality + gain)
            self.contamination = min(2, self.contamination + 1)
        reward = 2.0 * (self.quality - before) - 0.3 * (2 if action == "clean" else 1)
        reward -= 0.5 * (action == "measure") + 0.4 * (action == "clean")
        done = self.quality >= 3 or not self.valid()
        if done:
            reward += 10 if self.quality >= 3 else -5
        return self.state(), reward, done


def train(seed: int, episodes: int):
    rng = random.Random(seed)
    q = defaultdict(lambda: {a: 0.0 for a in ACTIONS})
    curve = []
    for ep in range(episodes):
        env = AnalysisEnv(rng.randrange(10**9))
        total = 0.0
        epsilon = max(0.03, 0.8 * (1 - ep / episodes))
        while env.valid():
            s = env.state()
            valid = env.valid()
            a = rng.choice(valid) if rng.random() < epsilon else max(valid, key=lambda x: (q[s][x], -ACTIONS.index(x)))
            s2, reward, done = env.step(a)
            target = reward + (0 if done else 0.92 * max(q[s2][x] for x in env.valid()))
            q[s][a] += 0.15 * (target - q[s][a])
            total += reward
            if done:
                break
        if (ep + 1) % max(1, episodes // 20) == 0:
            # 固定的留出种子评价当前贪心策略，避免用带探索噪声的训练回报冒充性能。
            check = [r for r in evaluate(q, range(20000, 20050)) if r["policy"] == "q_learning"]
            curve.append({"episode": ep + 1, "training_return": round(total, 3),
                          "heldout_return": round(sum(r["return"] for r in check) / len(check), 3),
                          "heldout_success": round(sum(r["success"] for r in check) / len(check), 3)})
    return q, curve


def choose(policy, env, q, rng, step):
    valid = env.valid()
    if policy == "q_learning":
        return max(valid, key=lambda a: (q[env.state()][a], -ACTIONS.index(a)))
    if policy == "random":
        return rng.choice(valid)
    if policy == "fixed":
        # 固定流程：每次测量前清洗；已稳定或清洁时跳过相应步骤。
        return next(a for a in ("wait", "clean", "measure")
                    if a in valid and (a != "wait" or env.unstable)
                    and (a != "clean" or env.contamination))
    # 即时贪心：优先读数，不考虑残留对后续测量的损害。
    return "measure" if "measure" in valid else valid[0]


def evaluate(q, seeds=range(1000, 1300)):
    rows = []
    for policy in ("q_learning", "fixed", "greedy", "random"):
        for seed in seeds:
            env = AnalysisEnv(seed)
            rng = random.Random(seed + 100000)
            total = 0.0
            step = 0
            while env.valid():
                _, reward, done = env.step(choose(policy, env, q, rng, step))
                total += reward
                step += 1
                if done:
                    break
            rows.append({"policy": policy, "seed": seed, "return": round(total, 3),
                         "success": int(env.quality >= 3), "sample_used": 4-env.sample,
                         "time_used": env.time, "reagent_used": env.reagent,
                         "quality": env.quality, "violations": env.violations,
                         "readout_faults": env.faults})
    return rows


def learning_curve_svg(curve):
    """只绘制固定留出种子的平均回报；SVG 自包含、可编辑。"""
    lo = min(r["heldout_return"] for r in curve) - 1
    hi = max(r["heldout_return"] for r in curve) + 1
    xmax = curve[-1]["episode"]
    points = " ".join(f'{70 + 800*r["episode"]/xmax:.1f},{300 - 240*(r["heldout_return"]-lo)/(hi-lo):.1f}' for r in curve)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 370" role="img" '
            f'aria-label="合成教学环境的固定留出种子平均回报曲线">'
            f'<rect width="960" height="370" fill="white"/><text x="480" y="30" text-anchor="middle" '
            f'font-size="23">Q-learning 固定留出种子平均回报（合成教学数据）</text>'
            f'<path d="M70 50V300H890" fill="none" stroke="#667" stroke-width="2"/>'
            f'<polyline points="{points}" fill="none" stroke="#245b89" stroke-width="3"/>'
            f'<text x="45" y="57">{hi:.1f}</text><text x="45" y="303">{lo:.1f}</text>'
            f'<text x="70" y="325">0</text><text x="850" y="325">{xmax}</text>'
            f'<text x="480" y="353" text-anchor="middle">训练回合</text></svg>')


def recovery_demo():
    """非幂等加液的回执故障注入；只演示协议逻辑，不控制仪器。"""
    cases = [
        {"request_id": "D-001", "physically_dispensed": True, "ack_received": False, "query": "completed"},
        {"request_id": "D-002", "physically_dispensed": False, "ack_received": False, "query": "not_started"},
        {"request_id": "D-003", "physically_dispensed": True, "ack_received": False, "query": "unknown"},
    ]
    for c in cases:
        if c["query"] == "completed":
            c["decision"] = "verify_volume_without_resend"
            c["additional_dispense"] = 0
        elif c["query"] == "not_started":
            c["decision"] = "resend_once_after_query"
            c["additional_dispense"] = 1
        else:
            c["decision"] = "pause_and_human_check"
            c["additional_dispense"] = 0
        c["duplicate_dispense"] = int(c["physically_dispensed"] and c["additional_dispense"] > 0)
    assert sum(c["duplicate_dispense"] for c in cases) == 0
    return {"synthetic_teaching_scenarios": True, "cases": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=int, default=6000)
    parser.add_argument("--eval", type=int, default=300)
    parser.add_argument("--out", type=Path, default=Path("ch17_results"))
    args = parser.parse_args()
    if args.train <= 0 or args.eval <= 0:
        parser.error("--train and --eval must be positive")
    q, curve = train(20261224, args.train)
    rows = evaluate(q, range(1000, 1000 + args.eval))
    args.out.mkdir(parents=True, exist_ok=True)
    for name, data in (("episodes.csv", curve), ("evaluation.csv", rows)):
        with (args.out / name).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    keys = ("return", "success", "sample_used", "time_used", "reagent_used", "quality", "violations", "readout_faults")
    summary = {p: {k: round(sum(r[k] for r in rows if r["policy"] == p) / args.eval, 3)
                   for k in keys} for p in ("q_learning", "fixed", "greedy", "random")}
    (args.out / "summary.json").write_text(json.dumps({"synthetic_teaching_data": True,
        "training_seed": 20261224, "evaluation_seeds": [1000, 1000 + args.eval - 1],
        "episodes": args.train, "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out / "learning_curve.svg").write_text(learning_curve_svg(curve), encoding="utf-8")
    (args.out / "fault_recovery.json").write_text(json.dumps(recovery_demo(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("合成教学数据；结果目录:", args.out.resolve())


if __name__ == "__main__":
    main()
