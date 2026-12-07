#!/usr/bin/env python3
"""Reproduce the compatibility checks on pinned local build artifacts."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
PROJECTS = {"revenue": ("contracts/audit", "contracts/receiver", "contracts/vault", "fixtures/wallet"),
            "vesting": ("contracts/receiver", "contracts/vesting", "fixtures/wallet")}
SDK_COMMIT = "072352bac1c682505625d60ed6b92ce6618db63c"


def require(predicate, message):
    if not predicate:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(sdk, pilot):
    meta = json.loads((sdk / "BUILD-MANIFEST.json").read_bytes())
    require(meta["bundle_version"] == "0.6.8" and meta["sdk_commit"] == SDK_COMMIT,
            "expected the pinned SDK 0.6.8 distribution")
    binary = sdk / "bin/avm-contract-build"
    def guard(before, after, expected):
        p = subprocess.run([sys.executable, str(ROOT / "abi_guard.py"), str(before), str(after),
                            "--sdk-builder", str(binary), "--json"], capture_output=True, timeout=30)
        require(p.returncode == expected, p.stdout.decode(errors="replace") + p.stderr.decode(errors="replace"))
        return json.loads(p.stdout)

    pairs = []
    for project, locations in PROJECTS.items():
        for location in locations:
            def artifact(version):
                return pilot / f"{project}-{version}/src/{location}/target/avm/contract.acab"
            before, after = artifact("0.6.7"), artifact("0.6.8")
            result = guard(before, after, 0)
            require(result["status"] == "compatible_in_scope", "unexpected comparison result")
            pairs.append({"project": project, "component": location, "baseline_acab_sha256": sha(before),
                          "candidate_acab_sha256": sha(after), "status": result["status"],
                          "changes": result["changes"]})
    minter = sdk / "examples/wallet/shellnet-shell-minter.acab"
    with tempfile.TemporaryDirectory() as work:
        baseline = json.loads(subprocess.check_output([str(binary), "abi", "--acab", str(minter), "--json"],
                                                     timeout=20))
        method = next(m for m in baseline["methods"] if m["name"] == "shellnet.mint")
        struct = next(t for t in baseline["types"] if t["type_id"] == method["input_type_id"])
        positions = {f["name"]: f for f in struct["body"]["fields"]}
        a, b = positions["amount"], positions["fuel_fee_shells"]
        require(a["type_id"] == b["type_id"], "negative control requires two equal-sized distinct fields")
        a["field_id"], b["field_id"] = b["field_id"], a["field_id"]
        # This is intentionally a synthetic JSON change, not built or signed code.
        candidate = Path(work) / "negative.json"
        candidate.write_text(json.dumps(baseline))
        negative = guard(minter, candidate, 1)
        require(any(c["code"] == "METHOD_INPUT_CHANGED" for c in negative["changes"]),
                "expected the changed wire positions to be rejected")
        malformed = Path(work) / "malformed.acab"
        malformed.write_bytes(b"ACAB")
        bad = guard(minter, malformed, 2)
        require(bad["status"] == "inconclusive", "malformed ACAB must be inconclusive")
    return {"scope": "public example ABI artifacts and a synthetic JSON negative control; no live contracts",
            "builder_sdk_commit": SDK_COMMIT, "builder_sha256": sha(binary),
            "pairs_0_6_7_to_0_6_8": pairs,
            "synthetic_field_id_swap": {"original_acab_sha256": sha(minter), "report": negative},
            "malformed_acab": bad["status"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--pilot-root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.sdk.resolve(), args.pilot_root.resolve()), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
