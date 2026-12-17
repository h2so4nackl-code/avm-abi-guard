# AVM ABI Guard v5.0.0

A dependency-free Python 3.10+ CLI that checks contract ABI declarations before
merging an Acki Nacki AVM upgrade. It compares binary ACAB via the installed
official SDK decoder, or its exported JSON. No keys, transactions or network
are needed.

## Run

    python3 abi_guard.py baseline.acab candidate.acab \
      --sdk-builder /path/to/avm-contract-build --deny-review
    python3 abi_guard.py baseline.abi.json candidate.abi.json --json --deny-review
    python3 -m unittest discover -s tests -v

For JSON inputs, export them yourself with the pinned SDK:

    avm-contract-build abi --acab contract.acab --json > contract.abi.json

Use a baseline from the trusted branch or previous release, not from the
candidate's commit. Run the guard from a trusted checkout in secure CI.
Give fork PRs no credentials and never use an SDK binary supplied by the
candidate. The included workflow tests the guard itself; to use it on a
contract PR, run the command above after building and collecting both ABIs.

| Exit | Meaning |
| --- | --- |
| 0 | Compatible **within declared scope** or explicit review is reported without the strict flag. |
| 1 | Breaking change, or a review finding with --deny-review. |
| 2 | Inconclusive: invalid inputs, unsupported schema, or decoding failed. Treat as CI failure, not a pass. |

## Guard policy

- Removed/reassigned method IDs, declared names or input/output layouts:
  breaking. New method IDs that leave the prior surface intact: additive.
- Existing event IDs, names and field contracts: strict by default, including
  added fields on an existing event. New event IDs: additive.
- Removed, renamed or reassigned error codes: breaking. Additions need
  review because downstream handling may assume a closed set. Message text
  alone is informational.
- Init and declared state root layout changes: breaking by policy; changed
  state schema identity alone: manual review. Actual migration and preserved
  business state require separate tests.
- Fields follow the SDK's field ID order. JSON list order alone and a
  consistent renumbering of internal type references do not indicate wire
  changes. Renaming a public field is treated conservatively because callers
  and decoders may refer to that name. Reports identify the first changed
  field inside each changed surface.
- Opaque bytes, fixed bytes and type ID zero expose no internal field
  contract. The report lists affected surfaces. Same byte lengths do not
  prove compatibility. Behavior, authorization, gas/FUEL, deployment and
  app-level semantics are not checked. An ABI hash change alone is metadata;
  the tool does not authenticate an exported JSON file.
- This release supports structs, fixed bytes and the primitive kinds listed in
  PRIMITIVE. Recursive/overdeep graphs and unknown kinds (including
  currently unsupported compound forms) are inconclusive. The guard does
  not guess future formats.

## Evidence

The pinned [SDK ABI export documentation](https://github.com/gosh-sh/avm-sdk/blob/072352bac1c682505625d60ed6b92ce6618db63c/docs/tooling-preview.md#inspect-abi-and-account-state)
and [event documentation](https://github.com/gosh-sh/avm-sdk/blob/072352bac1c682505625d60ed6b92ce6618db63c/docs/events.md#declare-the-event-in-the-abi)
describe the official surface.

evidence/sdk-comparison.json records seven actual ACAB pairs from local
Revenue Hub and Vesting Streams example builds, including wallet fixtures,
built with SDK 0.6.7 and 0.6.8. No declared incompatibilities were detected
in those pairs. As a negative control the official Shellnet minter ACAB's
export was modified in memory to swap field IDs for equal-size amount
and fee declarations; the guard rejected that synthetic JSON. Truncated
ACAB was separately reported as inconclusive. This is not a test of
Shellnet or Mainnet contracts.

To rerun the comparison from the same existing builds, pass the trusted
SDK distribution and the local pilot tree containing the seven pinned
artifact pairs. The evidence records the exact ACAB SHA-256 values.

    python3 verify_sdk.py --sdk /path/to/avm-sdk-linux-x86_64 --pilot-root /path/to/pilot

## Check a multi-contract upgrade (v1.21.0)

    python3 abi_guard.py --manifest examples/manifest.json --json --deny-review
    python3 abi_guard.py --version

A manifest has numeric `schema: 1` and an ordered `contracts` array with
1–32 entries. Each entry has a unique `name`, a `baseline` path and a
`candidate` path. Paths are relative to the manifest and cannot leave its
directory, including through symbolic links. The baseline and candidate
must refer to different files. The existing per-input decoder and size
bounds apply. If comparing ACAB files, supply the same trusted local
`--sdk-builder` as for single-pair mode. The supplied example is a synthetic
negative control: one compatible pair and one breaking pair.

The aggregate report preserves every contract's result and finding.
Inconclusive evidence returns 2 even if another pair is breaking, so the
missing evidence is not hidden; otherwise breaking returns 1, review
returns 1 with `--deny-review`, and compatibility returns 0. No result
authenticates the provenance of the baseline. Keep the manifests and
baselines under the trusted release process.

## Pin expected baseline bytes (v3.0.0)

In single-pair mode, pass `--baseline-sha256` with the 64 lowercase hex
characters previously obtained from the trusted baseline file. In manifest
mode, set `baseline_sha256` on each contract and pass
`--require-baseline-pins` so missing pins cannot silently pass. A mismatch
is inconclusive (exit 2), not an ABI verdict. Existing unpinned commands
remain compatible.

    python3 abi_guard.py --manifest examples/manifest-pinned.json --require-baseline-pins --json

This pin covers the original file bytes, not the declared ABI hash. For
ACAB it covers the bytes handed to the installed SDK decoder. A pin does
not authenticate a manifest supplied by a candidate; keep trusted pins
outside candidate control. The example is a synthetic negative control.


### Optional verification setting (v5.0.0)

To bind the verdict to the exact candidate bytes intended for release, pass `--candidate-sha256` in single-pair mode. In a manifest, set `candidate_sha256` per entry and use `--require-candidate-pins` to reject missing pins. Supply independently obtained hashes; a pin does not authenticate the publisher.
