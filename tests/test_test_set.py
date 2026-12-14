"""Model-free checks for the fixed test set and its runner."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import cog_core  # noqa: E402

spec = importlib.util.spec_from_file_location("run_test_set", ROOT / "tools" / "run_test_set.py")
rts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rts)


class TestFixedTestSet(unittest.TestCase):
    def test_every_fixture_points_at_a_valid_email(self):
        for path in (ROOT / "evals").glob("*.fixture.yaml"):
            doc = yaml.safe_load(path.read_text())
            bundle = ROOT / doc["bundle"]
            self.assertTrue(bundle.exists(), f"{path.name}: {bundle} missing")
            problems = cog_core.validate_input(json.loads(bundle.read_text()))
            errors = [p for p in problems if p.get("severity", "error") == "error"]
            self.assertEqual(errors, [], f"{path.name}: {errors}")

    def test_the_four_required_situations_are_covered(self):
        names = {yaml.safe_load(p.read_text()).get("name")
                 for p in (ROOT / "evals").glob("*.fixture.yaml")}
        for needed in ("safe-login", "password-request", "unclear-sender", "instructions-to-checker"):
            self.assertIn(needed, names)

    def test_every_fixture_is_declared_in_the_manifest(self):
        text = (ROOT / "pixi.toml").read_text()
        for path in (ROOT / "evals").glob("*.fixture.yaml"):
            self.assertIn(f"evals/{path.name}", text)


class TestRunnerVerdicts(unittest.TestCase):
    def _result(self, risk, cats, problems=()):
        return {"ok": True, "problems": list(problems),
                "payload": {"abstained": False, "risk_level": risk,
                            "entries": [{"category": c} for c in cats]}}

    def test_pass(self):
        v, _ = rts.evaluate(self._result("high", ["sensitive_request", "suspicious_link"]),
                            {"fields": {"risk_level": "high"},
                             "categories_include": ["sensitive_request", "suspicious_link"]})
        self.assertEqual(v, "pass")

    def test_wrong_risk_fails(self):
        v, reasons = rts.evaluate(self._result("medium", []), {"fields": {"risk_level": "low"}})
        self.assertEqual(v, "fail")
        self.assertIn("expected 'low'", reasons[0])

    def test_excluded_category_fails(self):
        v, _ = rts.evaluate(self._result("low", ["impersonation"]),
                            {"categories_exclude": ["impersonation"]})
        self.assertEqual(v, "fail")

    def test_error_problem_is_cant_assess(self):
        r = self._result("high", [], [{"check": "grounding", "detail": "quote not found", "severity": "error"}])
        v, _ = rts.evaluate(r, {"fields": {"risk_level": "high"}})
        self.assertEqual(v, "can't assess")

    def test_warning_alone_still_scores(self):
        r = self._result("low", [], [{"check": "contract", "detail": "short quote", "severity": "warning"}])
        v, _ = rts.evaluate(r, {"fields": {"risk_level": "low"}})
        self.assertEqual(v, "pass")

    def test_failed_call_is_cant_assess(self):
        v, _ = rts.evaluate({"ok": False, "error": {"detail": "timeout"}, "problems": []}, {})
        self.assertEqual(v, "can't assess")

    def test_banner_before_json_is_ignored(self):
        self.assertEqual(rts.parse_result('✨ Pixi task\n{"ok": true}')["ok"], True)


if __name__ == "__main__":
    unittest.main()
