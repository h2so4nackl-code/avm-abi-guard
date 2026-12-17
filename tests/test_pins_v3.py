import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "examples/baseline.json"
CANDIDATE = ROOT / "examples/candidate-compatible.json"


def run(*args):
    result = subprocess.run([sys.executable, str(ROOT / "abi_guard.py"), "--json", *args],
                            cwd=ROOT, capture_output=True, text=True, check=False)
    return result.returncode, json.loads(result.stdout)


class Pins(unittest.TestCase):
    def test_matching_pin(self):
        h = hashlib.sha256(BASELINE.read_bytes()).hexdigest()
        code, report = run(BASELINE, CANDIDATE, "--baseline-sha256", h)
        self.assertEqual(code, 0)
        self.assertEqual(report["baseline_file_sha256"], h)

    def test_wrong_bytes_inconclusive(self):
        code, report = run(BASELINE, CANDIDATE, "--baseline-sha256", "0"*64)
        self.assertEqual(code, 2)
        self.assertIn("SHA-256 mismatch", report["error"])

    def test_required_manifest_pin(self):
        code, report = run("--manifest", "examples/manifest.json", "--require-baseline-pins")
        self.assertEqual(code, 2)
        self.assertEqual(report["status"], "inconclusive")

    def test_pins_preserve_breaking_verdict(self):
        code, report = run("--manifest", "examples/manifest-pinned.json", "--require-baseline-pins")
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "breaking")
        self.assertTrue(all("baseline_file_sha256" in row for row in report["contracts"]))


    def test_candidate_pin_binds_the_report_to_reviewed_bytes(self):
        h = hashlib.sha256(CANDIDATE.read_bytes()).hexdigest()
        code, report = run(BASELINE, CANDIDATE, "--candidate-sha256", h)
        self.assertEqual(code, 0)
        self.assertEqual(report["candidate_file_sha256"], h)
        code, report = run(BASELINE, CANDIDATE, "--candidate-sha256", "0"*64)
        self.assertEqual(code, 2)
        self.assertIn("candidate file SHA-256 mismatch", report["error"])

    def test_required_candidate_manifest_pin(self):
        code, report = run("--manifest", "examples/manifest.json", "--require-candidate-pins")
        self.assertEqual(code, 2)
        self.assertIn("candidate SHA-256", report["error"])
