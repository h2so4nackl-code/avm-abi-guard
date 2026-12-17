"""Cross-contract ABI gate for a single bounded deployment manifest."""
from pathlib import Path
import re

MAX_CONTRACTS = 32


def baseline_pin(value, need, role="baseline"):
    need(type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value),
         f"{role} SHA-256 must be 64 lowercase hex characters")
    return value


def validate(manifest, need, require_pin=False, require_candidate_pin=False):
    need(type(manifest) is dict and set(manifest) == {"schema", "contracts"}
         and type(manifest["schema"]) is int and manifest["schema"] == 1
         and type(manifest["contracts"]) is list
         and 1 <= len(manifest["contracts"]) <= MAX_CONTRACTS,
         "manifest: expected schema 1 with 1–32 contracts")
    seen = set()
    for entry in manifest["contracts"]:
        fields = {"name", "baseline", "candidate"}
        need(type(entry) is dict and (fields <= set(entry) <= fields | {"baseline_sha256", "candidate_sha256"}),
             "manifest: each contract needs name, baseline and candidate")
        if require_pin or "baseline_sha256" in entry:
            baseline_pin(entry.get("baseline_sha256"), need)
        if require_candidate_pin or "candidate_sha256" in entry:
            baseline_pin(entry.get("candidate_sha256"), need, "candidate")
        alias = entry["name"]
        need(type(alias) is str and 0 < len(alias) <= 64
             and all(c.isascii() and (c.isalnum() or c in "_-.") for c in alias),
             "manifest: invalid contract name")
        need(alias not in seen, "manifest: duplicate contract name")
        seen.add(alias)
        for key in ("baseline", "candidate"):
            value = entry[key]
            need(type(value) is str and 1 <= len(value) <= 512 and value.isprintable(),
                 "manifest: invalid path")


def in_directory(root, value, need):
    relative = Path(value)
    need(not relative.is_absolute() and not relative.anchor and ".." not in relative.parts,
         "ABI path must be relative to the manifest without parent traversal")
    path = (root / relative).resolve(strict=True)
    need(path.is_relative_to(root) and path.is_file(), "ABI path must stay in the manifest directory")
    return path


def compare_manifest(manifest, location, load, compare, need, sdk_builder, handled_errors, scope, require_pin=False, require_candidate_pin=False):
    validate(manifest, need, require_pin, require_candidate_pin)
    root = location.resolve().parent
    counts = dict.fromkeys(("compatible_in_scope", "review", "breaking", "inconclusive"), 0)
    rows = []
    for entry in manifest["contracts"]:
        try:
            before = in_directory(root, entry["baseline"], need)
            after = in_directory(root, entry["candidate"], need)
            need(not before.samefile(after), "baseline and candidate refer to the same file")
            pin = entry.get("baseline_sha256")
            candidate_pin = entry.get("candidate_sha256")
            result = compare(load(before, sdk_builder, pin), load(after, sdk_builder, candidate_pin, "candidate"))
            if candidate_pin is not None:
                result["candidate_file_sha256"] = candidate_pin
            if pin is not None:
                result["baseline_file_sha256"] = pin
        except handled_errors as exc:
            result = {"status": "inconclusive", "error": str(exc)}
        counts[result["status"]] += 1
        rows.append({"contract": entry["name"], **result})
    status = next(s for s in ("inconclusive", "breaking", "review", "compatible_in_scope") if counts[s])
    return {"schema": 1, "status": status, "counts": counts, "scope": scope, "contracts": rows}
