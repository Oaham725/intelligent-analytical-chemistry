"""独立验收第 3 章 04_wheat_pca_pls.py 的数值与文件输出。

运行（仓库根目录）：
    python code/ch03_exercises/test_04_wheat_pca_pls.py -v
或在本目录下：
    python test_04_wheat_pca_pls.py -v
    python -m unittest discover -s . -p "test_*.py"

依赖：numpy、scikit-learn。全部数据为合成教学数据，不是实测小麦光谱。
若系统临时目录不可写（例如某些受限环境），可将 WHEAT_TEST_TMP 设为
一个可写目录后再运行测试。
"""
import csv
import contextlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "04_wheat_pca_pls.py"


def load_exercise():
    spec = importlib.util.spec_from_file_location("wheat_pca_pls_exercise", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


wheat = load_exercise()


@contextlib.contextmanager
def output_dir():
    """Temporary output directory.

    On machines where the default temp directory is restricted (for example
    some Windows sandboxes), set WHEAT_TEST_TMP to a writable directory.
    """
    override = os.environ.get("WHEAT_TEST_TMP")
    if not override:
        with tempfile.TemporaryDirectory() as tmp:
            yield Path(tmp)
        return
    root = Path(override)
    root.mkdir(parents=True, exist_ok=True)
    path = root / ("wheat_" + uuid.uuid4().hex)
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


class MetricsAndInputs(unittest.TestCase):
    def test_synth_matches_textbook_table(self):
        y = np.array([11.0, 13.0, 11.0, 13.0])
        raw = wheat.synth(np.repeat([-0.20, 0.20], 2), y)
        np.testing.assert_allclose(
            raw,
            [[0.18, 0.22], [0.22, 0.18], [0.58, 0.62], [0.62, 0.58]],
            atol=1e-15,
        )

    def test_metrics_units_bias_and_zero(self):
        rmse, bias = wheat.metrics([11.5, 12.5], [12.0, 13.0])
        self.assertAlmostEqual(rmse, 0.5)
        self.assertAlmostEqual(bias, 0.5)
        self.assertEqual(wheat.metrics([1.0, 2.0], [1.0, 2.0]), (0.0, 0.0))

    def test_inverse_demo_handles_regular_and_degenerate_cases(self):
        # 不应抛错；退化情形内部已经检查无穷多解与无精确解。
        wheat.inverse_demo()


class HandExample(unittest.TestCase):
    """对照正文 3.4.2、3.5.2、3.5.3、3.8 与传承题中的关键数值。"""

    def test_example_outputs(self):
        with output_dir() as out:
            wheat.example(out)

            scores = read_csv(out / "scores.csv")
            self.assertEqual([r["id"] for r in scores], ["S1", "S2", "S3", "S4"])
            for row in scores[:2]:
                self.assertAlmostEqual(float(row["rank1_x1"]), 0.20, places=6)
                self.assertAlmostEqual(float(row["rank1_x2"]), 0.20, places=6)
            self.assertAlmostEqual(float(scores[0]["t2"]), -0.04 / np.sqrt(2), places=10)

            errors = read_csv(out / "errors.csv")
            self.assertEqual(len(errors), 9)
            got = {
                (r["scenario"], r["method"], r["A"]): (
                    float(r["RMSEP_pp"]),
                    float(r["Bias_pp"]),
                )
                for r in errors
            }
            expected = {
                ("original", "PCR", "1"): (0.5, 0.0),
                ("original", "PCR", "2"): (0.0, 0.0),
                ("original", "PLS", "1"): (0.0, 0.0),
                ("common", "PCR", "1"): (0.5, 0.0),
                ("common", "PCR", "2"): (0.0, 0.0),
                ("common", "PLS", "1"): (0.0, 0.0),
                ("opposite", "PCR", "1"): (0.5, 0.0),
                ("opposite", "PCR", "2"): (0.5, 0.5),
                ("opposite", "PLS", "1"): (0.5, 0.5),
            }
            self.assertEqual(set(got), set(expected))
            for key, (rmse, bias) in expected.items():
                self.assertAlmostEqual(got[key][0], rmse, places=6)
                self.assertAlmostEqual(got[key][1], bias, places=6)

            predictions = read_csv(out / "predictions.csv")
            self.assertEqual(len(predictions), 12)
            self.assertEqual(
                [r["id"] for r in predictions[:4]], ["T1", "T2", "T3", "T4"]
            )
            for r in predictions:
                self.assertAlmostEqual(float(r["PCR1_pct"]), 12.0, places=5)
                if r["scenario"] == "original":
                    self.assertAlmostEqual(
                        float(r["PLS1_pct"]), float(r["ref_pct"]), places=5
                    )
                if r["scenario"] == "opposite":
                    self.assertAlmostEqual(
                        float(r["PLS1_pct"]), float(r["ref_pct"]) + 0.5, places=5
                    )

            t1 = read_csv(out / "T1.csv")
            self.assertEqual([r["scenario"] for r in t1], ["original", "common", "opposite"])
            self.assertAlmostEqual(float(t1[0]["T2"]), 0.1875, places=8)
            self.assertAlmostEqual(float(t1[0]["Q"]), 0.0002, places=8)
            self.assertAlmostEqual(float(t1[2]["T2"]), 0.1875, places=8)
            self.assertAlmostEqual(float(t1[2]["Q"]), 0.0, places=8)
            self.assertAlmostEqual(float(t1[2]["PLS_error_pp"]), 0.5, places=8)

    def test_rank_identity_and_sklearn_agreement(self):
        raw = np.random.default_rng(307).normal(size=(20, 6))
        s, p, t = wheat.check_svd(raw)
        # check_svd 已逐项断言；这里再核对主成分解释的是中心化后的 X。
        x = raw - raw.mean(axis=0)
        np.testing.assert_allclose(t @ p.T, x, atol=1e-10)
        np.testing.assert_allclose(s**2, np.sum(t**2, axis=0), atol=1e-10)


class GroupedExercise(unittest.TestCase):
    def test_grouped_outputs(self):
        with output_dir() as out:
            wheat.grouped_exercise(out)

            samples = read_csv(out / "grouped_samples.csv")
            self.assertEqual(len(samples), 96)
            self.assertEqual(sorted({int(r["batch"]) for r in samples}), [1, 2, 3, 4, 5, 6])

            nested = read_csv(out / "nested_cv.csv")
            self.assertEqual(len(nested), 18)
            self.assertEqual(
                {(int(r["held_out_batch"]), r["model"]) for r in nested},
                {(b, m) for b in range(1, 7) for m in ("MLR", "PCR", "PLS")},
            )
            for r in nested:
                self.assertGreaterEqual(float(r["RMSE_outer_pp"]), 0.0)
                if r["model"] == "MLR":
                    self.assertEqual(r["A"], "")
                else:
                    self.assertIn(int(r["A"]), range(1, 6))

            domain = read_csv(out / "domain.csv")
            self.assertEqual(
                [r["case"] for r in domain],
                ["demo_threshold_99pct", "extreme_score", "new_shape"],
            )
            self.assertEqual((domain[1]["T2_flag"], domain[1]["Q_flag"]), ("True", "False"))
            self.assertEqual((domain[2]["T2_flag"], domain[2]["Q_flag"]), ("False", "True"))

            svg = (out / "grouped_rmse.svg").read_text(encoding="utf-8")
            self.assertTrue(svg.lstrip().startswith("<svg"))
            self.assertIn("留出一个批次时的预测误差", svg)
            interpretation = (out / "interpretation.txt").read_text(encoding="utf-8")
            self.assertIn("误差方向为预测减参考", interpretation)
            self.assertIn("全部为合成教学数据", interpretation)


class CommandLine(unittest.TestCase):
    def test_cli_runs_and_writes_all_outputs(self):
        with output_dir() as tmp:
            out = tmp / "wheat_results"
            env = os.environ.copy()
            # 固定子进程输出的编码，避免 Windows 区域默认编码下中文路径解码失败。
            env["PYTHONIOENCODING"] = "utf-8"
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "--out", str(out)],
                cwd=HERE,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=180,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("Checks passed. Output:", proc.stdout)
            for name in (
                "scores.csv",
                "errors.csv",
                "predictions.csv",
                "T1.csv",
                "grouped_samples.csv",
                "nested_cv.csv",
                "grouped_rmse.svg",
                "domain.csv",
                "interpretation.txt",
            ):
                self.assertTrue((out / name).exists(), name)


if __name__ == "__main__":
    unittest.main()
