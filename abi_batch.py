"""Cross-contract ABI gate for a single bounded deployment manifest."""
from pathlib import Path

MAX_CONTRACTS = 32


def validate(manifest, need):
    need(type(manifest) is dict and set(manifest) == {"schema", "contracts"}
         and type(manifest["schema"]) is int and manifest["schema"] == 1
         and type(manifest["contracts"]) is list
         and 1 <= len(manifest["contracts"]) <= MAX_CONTRACTS,
         "manifest: expected schema 1 with 1–32 contracts")
    seen = set()
    for entry in manifest["contracts"]:
        need(type(entry) is dict and set(entry) == {"name", "baseline", "candidate"},
             "manifest: each contract needs name, baseline and candidate")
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


def compare_manifest(manifest, location, load, compare, need, sdk_builder, handled_errors, scope):
    validate(manifest, need)
    root = location.resolve().parent
    counts = dict.fromkeys(("compatible_in_scope", "review", "breaking", "inconclusive"), 0)
    rows = []
    for entry in manifest["contracts"]:
        try:
            before = in_directory(root, entry["baseline"], need)
            after = in_directory(root, entry["candidate"], need)
            need(not before.samefile(after), "baseline and candidate refer to the same file")
            result = compare(load(before, sdk_builder), load(after, sdk_builder))
        except handled_errors as exc:
            result = {"status": "inconclusive", "error": str(exc)}
        counts[result["status"]] += 1
        rows.append({"contract": entry["name"], **result})
    status = next(s for s in ("inconclusive", "breaking", "review", "compatible_in_scope") if counts[s])
    return {"schema": 1, "status": status, "counts": counts, "scope": scope, "contracts": rows}
