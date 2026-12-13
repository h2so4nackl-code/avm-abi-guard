import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_abi_guard import APP, fixture


def run(*args):
    return subprocess.run([sys.executable, str(APP), *map(str,args)],
                          capture_output=True, timeout=5)


class ManifestCLI(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.manifest = self.root/"manifest.json"
        old = fixture()
        changed = fixture()
        changed["methods"] = []
        review = fixture()
        review["state_schema_id"] = "c"*64
        for n,value in (("old",old),("same",old),("broken",changed),("review",review)):
            (self.root/(n+".json")).write_text(json.dumps(value))

    def manifest_with(self, rows, flags=()):
        if isinstance(rows,list):
            rows = {"schema":1,"contracts":rows}
        self.manifest.write_text(json.dumps(rows))
        result = run("--manifest",self.manifest,"--json",*flags)
        return result.returncode, json.loads(result.stdout)

    @staticmethod
    def pair(name, candidate, baseline="old"):
        return dict(name=name, baseline=baseline+".json", candidate=candidate+".json")

    def test_version(self):
        r = run("--version")
        self.assertEqual(r.returncode,0)
        self.assertTrue(r.stdout.strip().endswith(b"1.21.0"))

    def test_exit_zero_and_stable_order_with_compatible_pairs(self):
        code,r = self.manifest_with([self.pair("z","same"),self.pair("a","same")])
        self.assertEqual(code,0)
        self.assertEqual(r["status"],"compatible_in_scope")
        self.assertEqual([x["contract"] for x in r["contracts"]],["z","a"])

    def test_breaking_cases_keep_other_results(self):
        code,r = self.manifest_with([self.pair("stable","same"),self.pair("removed","broken")])
        self.assertEqual(code,1)
        self.assertEqual(r["counts"]["compatible_in_scope"],1)
        self.assertEqual(r["contracts"][1]["changes"][0]["code"],"METHOD_REMOVED")

    def test_review_only_strict(self):
        for flags,expected in (((),0),(("--deny-review",),1)):
            with self.subTest(flags=flags):
                code,r = self.manifest_with([self.pair("comment","review")],flags)
                self.assertEqual(code,expected)
                self.assertEqual(r["status"],"review")

    def test_missing_evidence_has_priority_and_keeps_breaks(self):
        code,r = self.manifest_with([self.pair("missing","unknown"),self.pair("removed","broken")])
        self.assertEqual(code,2)
        self.assertEqual(r["counts"]["inconclusive"],1)
        self.assertEqual(r["counts"]["breaking"],1)

    def test_strict_schema_names_and_duplicates(self):
        datasets = [dict(schema=True,contracts=[self.pair("a","same")]),
                    [], [self.pair("a","same"),self.pair("a","broken")],
                    [self.pair("unsafe\nname","same")], [self.pair("x","same")]*33]
        for rows in datasets:
            with self.subTest(rows=rows):
                code,r = self.manifest_with(rows)
                self.assertEqual(code,2)
                self.assertEqual(r["status"],"inconclusive")

    def test_symlink_and_parent_escape(self):
        with tempfile.TemporaryDirectory() as other:
            file = Path(other)/"outside.json"
            file.write_text(json.dumps(fixture()))
            (self.root/"escape.json").symlink_to(file)
            code,r = self.manifest_with([self.pair("outside","escape"),
                                         self.pair("parent","../old"),
                                         self.pair("absolute",str(file)[:-5])])
            self.assertEqual(code,2)
            self.assertEqual(r["counts"]["inconclusive"],3)
            self.assertIn("stay in the manifest directory",r["contracts"][0]["error"])

    def test_alias_or_identical_path_cannot_be_its_own_baseline(self):
        (self.root/"alias.json").hardlink_to(self.root/"old.json")
        code,r = self.manifest_with([self.pair("same","old"),self.pair("alias","alias")])
        self.assertEqual(code,2)
        self.assertTrue(all("same file" in a["error"] for a in r["contracts"]))

    def test_duplicate_keys_and_large_input(self):
        for contents in (b'{"schema":1,"schema":1,"contracts":[]}', b" "*((1<<20)+1)):
            self.manifest.write_bytes(contents)
            result=run("--manifest",self.manifest,"--json")
            self.assertEqual(result.returncode,2)
            self.assertEqual(json.loads(result.stdout)["status"],"inconclusive")

    def test_no_mixing_positional_and_manifest(self):
        r = run("--manifest",self.manifest,self.root/"old.json",self.root/"same.json")
        self.assertEqual(r.returncode,2)
        self.assertIn(b"cannot be combined",r.stderr)

    def test_documented_example(self):
        r = run("--manifest",APP.parent/"examples"/"manifest.json","--json","--deny-review")
        self.assertEqual(r.returncode,1)
        self.assertEqual(json.loads(r.stdout)["counts"]["breaking"],1)


if __name__ == "__main__":
    unittest.main()
