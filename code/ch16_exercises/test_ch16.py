"""Run with python code/ch16_exercises/test_ch16.py from the repository root."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["MPLBACKEND"] = "Agg"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import ch16


class AuditTests(unittest.TestCase):
    def test_examples(self):
        for case, response, expected in [
            ("volume_error", "y", "稀释倍数与原始体积不符"), ("volume_ok", "y", 25.0),
            ("pass", "y", 25.0), ("limit", "y", 25.0),
            ("manual_hold", "n", "人工"), ("qc_fail", "y", "质控偏差"),
            ("range_fail", "y", "超出"), ("missing_D", "y", "缺失")
        ]:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                src = Path(temp) / (case + ".csv")
                shutil.copyfile(HERE / src.name, src)
                with patch("builtins.input", return_value=response):
                    result = ch16.main(src)
                report = json.loads(next(Path(temp).glob("ch16_*/audit.json")).read_text(encoding="utf8"))
                if isinstance(expected, float):
                    self.assertEqual(result, 0)
                    self.assertEqual(report["result"]["original_mg_L"], expected)
                    self.assertEqual([x["tool"] for x in report["log"]], list(ch16.TOOLS))
                    self.assertTrue(list(Path(temp).glob("ch16_*/calibration.png")))
                else:
                    self.assertEqual(result, 1)
                    self.assertIsNone(report["result"])
                    self.assertIn(expected, report["reason"])

    def test_signed_limits(self):
        import csv
        with (HERE / 'pass.csv').open(encoding='utf8') as f:
            data = ch16.check_units(list(csv.DictReader(f)))
        fit = ch16.fit_model(data['x'], data['y'])
        for absorbance, bias, allowed in [
            ('0.3999', -5.025, False), ('0.4000', -5, True),
            ('0.4400', 5, True), ('0.4401', 5.025, False)
        ]:
            with self.subTest(A=absorbance):
                data['qc']['A'] = absorbance
                log = {}
                def run():
                    return ch16.verify(**data, k=fit['k'], b=fit['b'], diagnostic=log)
                if allowed:
                    self.assertEqual(run(), 25)
                else:
                    with self.assertRaisesRegex(ValueError, '质控偏差'):
                        run()
                self.assertAlmostEqual(log['bias_pct'], bias)

    def test_permissions_and_order(self):
        for tool in ("write_device", "fit"):
            ch16.audit_log.clear()
            with self.assertRaises(PermissionError):
                ch16.call_tool(tool, {})
            with self.assertRaises(PermissionError):
                ch16.call_tool("check_units", {"rows": []})

    def test_identity_and_method(self):
        import csv
        with (HERE / 'pass.csv').open(encoding='utf8') as ff:
            rows = list(csv.DictReader(ff))
        for key, value, error in [('id', ' S0 ', '重复'), ('unit', 'g/L', '单位'),
                                  ('role', 'qc', '一个样品'), ('method', 'IR', '方法'),
                                  ('A', 'NaN', '无效')]:
            bad = rows[:-1] + [dict(rows[-1], **{key:value})]
            if key == 'role':
                bad[-1]['c'] = '4.000'  # 保持质控浓度有效，单独检验角色数量
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, error):
                ch16.check_units(bad)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            ch16.fit_model([1, 1, 1], [1, 2, 3])
        with self.assertRaises(ValueError):
            ch16.check_units([{"id": "U1"}, {"id": "U1"}])
        with self.assertRaises(ValueError):
            ch16.check_units([{"id": "U1", "unit": "g/L"}])


if __name__ == "__main__":
    unittest.main()
