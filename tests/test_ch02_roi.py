"""从仓库根目录运行 python -B -m unittest discover -s tests -p test_ch02_roi.py。"""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1] / "code/ch02_exercises/04_roi_audit.py"
spec = importlib.util.spec_from_file_location("roi_audit", SCRIPT)
roi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(roi)


class TestROIAudit(unittest.TestCase):
    def test_manifests(self):
        full = roi.read_manifest(roi.DATA / "all.csv")
        sub = roi.read_manifest(roi.DATA / "subset600.csv")
        self.assertEqual(roi.check_subset(full, sub), 60)
        self.assertEqual(len(full.keys() & sub.keys()), 600)
        self.assertEqual(len(full.keys() | sub.keys()), 2770)
        for rows, sizes in [(full, (1939, 554, 277)), (sub, (420, 120, 60))]:
            counts = Counter(row["split"] for row in rows.values())
            self.assertEqual(tuple(counts[key] for key in roi.SPLITS), sizes)
            self.assertEqual(rows[roi.SAMPLE]["split"], "test")

    def test_bad_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "example.csv"
            for rows, reason in [
                ("a,g,0,train\na,g,0,train", "编号重复"),
                ("a,g,0,train\nb,g,0,test", "跨越"),
                ("a,g,0,other", "划分有误"),
                ("a,,0,train", "编号有误"),
            ]:
                with self.subTest(rows=rows):
                    path.write_text("sample_id,group_id,label,split\n" + rows, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, reason):
                        roi.read_manifest(path)

    def test_changed_split_cli(self):
        source = (roi.DATA / "subset600.csv").read_text(encoding="utf-8")
        changed = source.replace("overlap_0125,overlap_0125,1,test", "overlap_0125,overlap_0125,1,train")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "changed.csv"
            path.write_text(changed, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(SCRIPT), "--check-subset", str(path)],
                cwd=tmp, capture_output=True, encoding="utf-8",
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("overlap_0125", result.stderr)
        self.assertIn("split", result.stderr)

    def test_profiles(self):
        with Image.open(roi.DATA / "overlap_0125.png") as image:
            rgb = np.asarray(image)
        self.assertEqual(rgb[96, 84].tolist(), [44, 255, 202])
        for sigma, expected in [
            (0, [44.0, 255.0, 0.0, 255.0]),
            (6, [110.9, 244.3, 0.0, 244.3]),
            (24, [84.0, 93.2, 54.2, 39.0]),
        ]:
            line = roi.smooth(rgb[:, :, 0], sigma)[96]
            result = [line[84], *roi.peak_metrics(line)]
            np.testing.assert_allclose(result, expected, atol=0.05, rtol=0)

    def test_constant_image_stays_constant(self):
        flat = np.full((224, 224), 44)
        np.testing.assert_allclose(roi.smooth(flat, 6), flat)

    def test_training_stats(self):
        for name, count, expected in [("all", 1939, 0.5557), ("subset600", 420, 0.5529)]:
            mean, std = roi.training_stats(name, count)
            self.assertAlmostEqual((44 / 255 - mean[0]) / std[0], expected, places=4)
            with self.assertRaisesRegex(ValueError, "数量"):
                roi.training_stats(name, count + 1)

    def test_altered_zip(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(roi, "DATA", Path(tmp)):
            (roi.DATA / "roi_2770.zip").write_bytes(b"incomplete")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                roi.verify_archive({}, {})

    @unittest.skipUnless((roi.DATA / "roi_2770.zip").is_file(), "未下载完整图包")
    def test_archive(self):
        full = roi.read_manifest(roi.DATA / "all.csv")
        sub = roi.read_manifest(roi.DATA / "subset600.csv")
        self.assertEqual(roi.verify_archive(full, sub), roi.ARCHIVE_SHA256)
        sub[roi.SAMPLE]["group_id"] = "changed"
        with self.assertRaisesRegex(ValueError, roi.SAMPLE):
            roi.verify_archive(full, sub)

    @unittest.skipUnless((roi.DATA / "roi_2770.zip").is_file(), "未下载完整图包")
    def test_altered_histogram_with_same_total(self):
        full = roi.read_manifest(roi.DATA / "all.csv")
        sub = roi.read_manifest(roi.DATA / "subset600.csv")
        changed = roi.training_histogram("all", 1939)
        changed[0, 0] -= 1
        changed[1, 0] += 1
        with patch.object(roi, "training_histogram", return_value=changed):
            with self.assertRaisesRegex(ValueError, "像素频数"):
                roi.verify_archive(full, sub)


if __name__ == "__main__":
    unittest.main()
