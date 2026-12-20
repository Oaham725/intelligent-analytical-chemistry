"""Run from the repository root with python tests/test_ch02.py."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import importlib
import json
import sys
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code/ch02_exercises"))
audit = importlib.import_module("01_data_audit")
signal = importlib.import_module("02_spectral_preprocessing")


class ChapterChecks(unittest.TestCase):
    def test_dictionary_matches_csv(self):
        d = json.loads(audit.DICTIONARY_PATH.read_text(encoding="utf-8"))
        self.assertEqual(set(d), {"raw", "axis", "sample_table", "variable_table", "history", "quality_flag"})
        path = audit.HERE / d["raw"]["file"]
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), d["raw"]["sha256"])
        axis, x = audit.read_file(audit.FILE_SPECS[0])
        self.assertEqual(x.shape, (24, 701))
        np.testing.assert_equal(axis, np.arange(400, 1801, 2))
        np.testing.assert_equal(d["axis"]["values"], axis)
        np.testing.assert_equal([v["wavenumber_cm-1"] for v in d["variable_table"]], axis)
        self.assertEqual(len(d["sample_table"]), 24)
        self.assertEqual(len(d["quality_flag"]), 24)
        self.assertEqual(len(set(s["sample_id"] for s in d["sample_table"])), 12)
        self.assertEqual(d["quality_flag"][3]["missing_columns"], [120])
        self.assertEqual(d["quality_flag"][8]["saturated_columns"], list(range(300, 305)))
        self.assertEqual(np.isnan(x).sum(), 1)
        self.assertEqual((x >= 65535).sum(), 5)
        b, y = audit.read_file(audit.FILE_SPECS[1])
        np.testing.assert_equal(b[::-1], axis)
        np.testing.assert_equal(y[:, ::-1], x)

    def test_axis_direction_is_separate_from_grid_alignment(self):
        reports = []
        for spec, (ascending, descending) in zip(
            audit.FILE_SPECS, [(True, False), (False, True), (False, False)]
        ):
            with self.subTest(file=spec["label"]):
                axis, data = audit.read_file(spec)
                summary = audit.summarise_axis(axis, spec["unit"])
                row = audit.audit_rows(audit.make_sample_table(), data, axis)
                reports.append(axis)
                self.assertEqual(row["axis_monotonic"], summary["monotonic"])
                self.assertEqual(row["axis_monotonic"], ascending or descending)
                self.assertEqual((row["axis_ascending"], row["axis_descending"]),
                                 (ascending, descending))
        a, b, _ = reports
        self.assertFalse(audit.grids_compatible(a, b, "cm^-1", "cm^-1"))
        self.assertTrue(audit.grids_compatible(a, b[::-1], "cm^-1", "cm^-1"))

    def test_peak_metrics_preserve_direction_independent_results(self):
        x = signal.X_AXIS
        for name, y in [("clean", signal.CLEAN_DIAG), ("noisy", signal.RAW_DIAG)]:
            with self.subTest(spectrum=name):
                forward = signal.peak_metrics(y, x, 900, 1100)
                reverse = signal.peak_metrics(y[::-1], x[::-1], 900, 1100)
                self.assertGreater(forward["fwhm"], 0)
                self.assertGreater(forward["area"], 0)
                for key in ("position", "height", "fwhm", "area"):
                    self.assertAlmostEqual(reverse[key], forward[key], places=10)
                if name == "clean":
                    self.assertAlmostEqual(forward["fwhm"], 42.3894, places=4)
                    self.assertAlmostEqual(forward["area"], 45.1170, places=4)

    def test_signed_area_survives_axis_reversal(self):
        # 窄正峰叠加宽负谷，积分为负，不能用绝对值修补倒序问题。
        x = signal.X_AXIS
        y = signal.gaussian(x, 1000, 3) - signal.gaussian(x, 1000, 23, .4)
        forward = signal.peak_metrics(y, x, 900, 1100)
        reverse = signal.peak_metrics(y[::-1], x[::-1], 900, 1100)
        self.assertLess(forward["area"], 0)
        self.assertAlmostEqual(reverse["area"], forward["area"], places=10)

    def test_peak_metrics_audit_entire_axis_before_windowing(self):
        # 缺陷故意放在峰窗外，避免先截取正常区间后漏检。
        for defect in ("duplicate", "unordered", "nonfinite"):
            with self.subTest(defect=defect):
                x = signal.X_AXIS.copy()
                if defect == "duplicate":
                    x[1] = x[0]
                elif defect == "unordered":
                    x[1], x[2] = x[2], x[1]
                else:
                    x[0] = np.nan
                with self.assertRaisesRegex(ValueError, "审计"):
                    signal.peak_metrics(signal.CLEAN_DIAG, x, 900, 1100)

    def test_peak_metrics_reject_unusable_window(self):
        x, y = signal.X_AXIS, signal.CLEAN_DIAG
        with self.assertRaises(ValueError):
            signal.peak_metrics(y[:-1], x, 900, 1100)
        missing = y.copy()
        missing[600] = np.nan
        with self.assertRaisesRegex(ValueError, "审计"):
            signal.peak_metrics(missing, x, 900, 1100)
        for lo, hi in [(1100, 900), (990, 1010), (2000, 2200)]:
            with self.subTest(bounds=(lo, hi)), self.assertRaises(ValueError):
                signal.peak_metrics(y, x, lo, hi)

    def test_units_direction_and_duplicate_axes(self):
        a = np.arange(400., 410., 2.)
        dup = np.array([400., 402., 402., 406., 408.])
        self.assertTrue(audit.grids_compatible(a, a.copy(), "cm^-1", "cm^-1"))
        for other, unit, code in [(a[::-1], "cm^-1", "order"), (a, "nm", "unit"),
                                  (dup, "cm^-1", "duplicate_coordinates"), (2*a, "cm^-1", "interval")]:
            self.assertFalse(audit.grids_compatible(a, other, "cm^-1", unit))
            self.assertIn(code, audit.difference_classes(a, other, audit.summarise_axis(a, "cm^-1"),
                                                        audit.summarise_axis(other, unit)))
        self.assertFalse(audit.grids_compatible(dup, dup, "cm^-1", "cm^-1"))

    def test_repair_does_not_overwrite(self):
        with TemporaryDirectory() as tmp, patch.object(audit, "SPECTRA_DIR", Path(tmp)):
            path = Path(tmp) / audit.FILE_SPECS[0]["file"]
            path.write_bytes(b"408,406,406,400\n4,3,2,1\n")
            audit.ensure_example_files()
            self.assertEqual(path.read_bytes(), b"408,406,406,400\n4,3,2,1\n")
            a, x = audit.read_file(audit.FILE_SPECS[0])
            self.assertFalse(x.flags.writeable)
            self.assertEqual(audit.summarise_axis(a, "cm^-1")["duplicate_coordinates"], 1)

    def test_conflict_is_not_a_new_repeat(self):
        meta = audit.make_sample_table().iloc[:5].copy()
        meta.loc[3, "replicate"] = 1
        r = audit.audit_rows(meta, np.ones((5, 2)), np.arange(2))
        self.assertEqual((r["independent_samples"], r["replicate_groups"],
                          r["duplicate_measurement_rows"], r["conflicting_replicate_rows"]), (3, 1, 2, 2))

    def test_calibration(self):
        s = signal
        tr, te = s.TRAIN_INDEX, s.TEST_INDEX
        self.assertFalse(set(tr) & set(te))
        self.assertFalse(s.raw.flags.writeable)
        np.testing.assert_allclose(s.msc_reference, s.raw[tr].mean(axis=0))
        for name, expected in zip(["raw", "baseline", "snv", "msc", "sg"], [.1951,.2711,.1539,.1946,.0720]):
            x = s.preprocess(name, s.raw, s.msc_reference)
            rmse = s.ridge_test_rmse(x[tr], s.CONCENTRATION[tr], x[te], s.CONCENTRATION[te])
            self.assertAlmostEqual(rmse, expected, places=4)

    def test_peak_and_interpolation(self):
        s = signal
        x = s.X_AXIS
        y = s.savgol_filter(s.CLEAN_DIAG, 71, 3)
        before, after = [s.peak_metrics(v, x, 900, 1100) for v in (s.CLEAN_DIAG, y)]
        self.assertAlmostEqual(after["height"]/before["height"], .9159, places=4)
        self.assertAlmostEqual(after["area"]/before["area"], 1.0019, places=4)
        self.assertAlmostEqual(after["fwhm"]-before["fwhm"], 5.69, places=2)
        double = s.PEAK_MAIN + s.gaussian(x, 1070, 2, .7)
        self.assertAlmostEqual(s.peak_metrics(double, x, 900, 1100)["fwhm"], 42.39, places=1)

    def test_covariance_figure(self):
        root = ET.parse(ROOT / "assets/graphs/ch02-interp-covariance.svg")
        cells = root.findall(".//{http://www.w3.org/2000/svg}text[@class='t cell']")
        values = np.array([float(t.text.replace("σ²", "") or "1") for t in cells])
        sigma = values[:25].reshape(5, 5)
        A = values[25:45].reshape(4, 5)
        actual = values[45:].reshape(4, 4)
        np.testing.assert_equal(sigma, np.eye(5))
        np.testing.assert_equal(A, (np.eye(5)[:-1]+np.eye(5)[1:])/2)
        np.testing.assert_equal(actual, A @ sigma @ A.T)


if __name__ == "__main__":
    unittest.main(verbosity=2)
