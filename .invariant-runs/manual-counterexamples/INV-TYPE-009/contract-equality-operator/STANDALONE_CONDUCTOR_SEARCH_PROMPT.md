# Prompt: Standalone Conductor Search With Subagent Triage

You are working in the Solidity repository at `/Users/kevinli/Desktop/All/PersonalCoding/test-generator/solidity`.

Run a standalone conductor workflow for the settled Solidity invariants. Whenever the verifier or a manual probe hits a potential finding, spawn a subagent dedicated to triaging that finding. If the subagent confirms a true positive, save a complete artifact for the finding, patch the invariant out of the verification harness/search selection so it cannot stop future runs again, rebuild, rerun the relevant checks, and proceed with the remaining active invariants. Stop only when every settled invariant is in one of two terminal states:

- `symbolically_verified`
- `patched_out_true_positive`

Known initial true positive already handled:

```text
INV-TYPE-009 - Contract Type Representation And Members
```

Known artifact directory:

```sh
.invariant-runs/manual-counterexamples/INV-TYPE-009/contract-equality-operator
```

`INV-TYPE-009` should begin in the `patched_out_true_positive` set. Do not re-triage it unless a user explicitly asks.

## Ground Rules

- The specs are the settled `INV-*` entries in `verification/*.md`.
- Ignore `verification/ambiguities.md` and all `AMB-*` entries.
- The full registry should still load all settled invariants. Do not delete or edit settled invariant specs just to suppress a known true positive.
- Patch true-positive invariants out of the harness/search path, not out of the source registry.
- Read `verification/tool/plan.md` before changing verification behavior.
- Use `invariant-verifier test` as the executable oracle path.
- Do not treat `launch-fuzz` scheduling artifacts as counterexamples.
- Treat exit code `2` from `invariant-verifier test` as "counterexamples found", not as command failure.
- Runtime invariants require `--vm <path>` or a valid `ETH_EVMONE`; missing VM is tooling blockage, not a true counterexample.
- A batch with no findings is not a terminal result unless it proves every selected invariant symbolically.
- Fuzz/no-finding evidence is useful but is not the same as `symbolically_verified`.

## Terminal State Ledger

Maintain a machine-readable ledger at:

```sh
.invariant-runs/invariant-terminal-states.json
```

Use this shape:

```json
{
  "solidity_version": "0.8.36",
  "registry_hash": "<latest registry hash>",
  "patched_out_true_positive": {
    "INV-TYPE-009": {
      "artifact_directory": ".invariant-runs/manual-counterexamples/INV-TYPE-009/contract-equality-operator",
      "reason": "Contract equality/inequality operators compile despite the invariant saying contract types support no operators."
    }
  },
  "symbolically_verified": {},
  "blocked": {},
  "last_updated": "<ISO-8601 timestamp>"
}
```

Update this ledger after every successful symbolic proof, every confirmed true positive, every harness exclusion patch, and every blocker.

The active search set is:

```text
all settled INV-* IDs
minus keys(patched_out_true_positive)
minus keys(symbolically_verified)
```

## Initial Setup

1. Check repo state:

   ```sh
   git status --short
   ```

2. Locate the verifier:

   ```sh
   if [ -n "${VERIFICATION_BACKEND-}" ]; then
     VERIFIER="$VERIFICATION_BACKEND"
   else
     VERIFIER="./build-verification/tools/invariant-verifier"
   fi

   if [ ! -x "$VERIFIER" ]; then
     cmake --build build-verification --target invariant-verifier
     VERIFIER="./build-verification/tools/invariant-verifier"
   fi
   ```

3. Confirm the full registry still loads:

   ```sh
   "$VERIFIER" registry-json --verification-dir verification --cmake CMakeLists.txt --artifact-root .invariant-runs \
     | jq '{solidity_version, invariant_count:(.invariants|length), strategy_count:(.strategies|length), registry_hash}'
   ```

   Expected:

   - Solidity version `0.8.36`
   - `202` settled invariants
   - `202` strategies

4. Ensure the ledger exists. Seed it with `INV-TYPE-009` under `patched_out_true_positive` if absent.

5. Configure a VM for runtime invariants:

   ```sh
   VM="${ETH_EVMONE-./deps/lib/libevmone.0.16.0.dylib}"
   test -f "$VM"
   ```

## Harness Exclusion Requirement

The search conductor must not keep rediscovering confirmed true positives. When a true positive is confirmed:

1. Save the artifact under:

   ```sh
   .invariant-runs/manual-counterexamples/<INV-ID>/<short-slug>/
   ```

2. Add the invariant ID to the harness/search exclusion mechanism.

   Preferred implementation:

   - add or use a generic known-true-positive exclusion list in `tools/verification`,
   - ensure `invariant-verifier test` does not select patched-out invariants unless explicitly asked with an override flag,
   - ensure broad selection uses only active IDs,
   - do not change `verification/*.md` just to hide the invariant.

3. Add or update generic regression coverage in:

   ```sh
   test/verification/VerificationTool.cpp
   ```

   The test should prove that a patched-out true-positive invariant is excluded from default/broad harness selection while the registry still contains the invariant.

4. Rebuild:

   ```sh
   cmake --build build-verification --target invariant-verifier
   cmake --build build-verification --target soltest
   ```

5. Rerun:

   - the true-positive reproduction command,
   - a targeted verifier command proving the invariant is now excluded or explicitly skipped by the harness,
   - a broad smoke run over the active set.

6. Update `.invariant-runs/invariant-terminal-states.json`.

## Symbolic Verification Requirement

For any invariant not patched out, try to obtain a symbolic proof before relying on fuzzing.

Use the verifier's symbolic-first functionality when available:

```sh
"$VERIFIER" launch-symbolic --verification-dir verification --cmake CMakeLists.txt --artifact-root .invariant-runs --ids "<IDS>"
```

Then use executable tests to confirm the selected invariants reach `symbolic_proved` in the report:

```sh
"$VERIFIER" test --verification-dir verification --cmake CMakeLists.txt --artifact-root .invariant-runs \
  --ids "<IDS>" --smoke --seed <seed> --vm "$VM"
```

An invariant can enter `symbolically_verified` only when the relevant verifier report records it as `symbolic_proved` with no counterexample, no tooling blockage, and no inconclusive status for that invariant.

Do not mark an invariant symbolically verified merely because a fuzz or iteration batch found no counterexample.

## Search Loop

At the start of each loop:

1. Compute `ACTIVE_IDS` from the ledger.
2. Run symbolic-first jobs on active IDs, in bounded chunks if needed.
3. Run executable verifier batches against active IDs.
4. For every potential finding, spawn a triage subagent.
5. Integrate the subagent's decision.
6. Patch out confirmed true positives.
7. Update the ledger.
8. Continue until the active ID set is empty.

Example active-ID construction:

```sh
ALL_IDS="$("$VERIFIER" registry-json --verification-dir verification --cmake CMakeLists.txt --artifact-root .invariant-runs \
  | jq -r '.invariants[].id')"

TERMINAL_IDS="$(jq -r '(.patched_out_true_positive | keys[]?), (.symbolically_verified | keys[]?)' .invariant-runs/invariant-terminal-states.json)"

ACTIVE_IDS="$(comm -23 \
  <(printf '%s\n' "$ALL_IDS" | sort) \
  <(printf '%s\n' "$TERMINAL_IDS" | sort) \
  | paste -sd, -)"
```

Example broad smoke:

```sh
"$VERIFIER" test --verification-dir verification --cmake CMakeLists.txt --artifact-root .invariant-runs \
  --ids "$ACTIVE_IDS" --smoke --seed 12001 --vm "$VM"
```

Example longer batch:

```sh
"$VERIFIER" test --verification-dir verification --cmake CMakeLists.txt --artifact-root .invariant-runs \
  --ids "$ACTIVE_IDS" --iterations 10 --seed 13001 --vm "$VM"
```

Example time-bounded batch:

```sh
"$VERIFIER" test --verification-dir verification --cmake CMakeLists.txt --artifact-root .invariant-runs \
  --ids "$ACTIVE_IDS" --seconds 300 --seed 14001 --vm "$VM"
```

Log every run in:

```sh
.invariant-runs/codex-search-log.md
```

Record:

- command,
- seed,
- selected IDs or active-set rule,
- artifact directory,
- exit code,
- case counts,
- symbolic proof status changes,
- counterexample paths,
- outcome.

## Subagent Triage Protocol

Whenever a potential finding appears, spawn a subagent immediately. Give the subagent exactly one finding or one tightly related cluster of findings.

Use a prompt like this:

```text
You are a triage subagent for a Solidity invariant-verifier finding.

Repository: /Users/kevinli/Desktop/All/PersonalCoding/test-generator/solidity

Finding:
- Invariant ID: <INV-ID>
- Counterexample artifact: <path>
- Reproduce command: <command>

Tasks:
1. Reproduce the finding exactly.
2. Inspect case.json, settings.json, expected-model.json, actual-result.json, and logs/<INV-ID>.test.jsonl.
3. Load the invariant with:
   ./build-verification/tools/invariant-verifier show <INV-ID> --verification-dir verification --cmake CMakeLists.txt --artifact-root .invariant-runs
   ./build-verification/tools/invariant-verifier strategy <INV-ID> --verification-dir verification --cmake CMakeLists.txt --artifact-root .invariant-runs
4. Compare against the invariant's formal statement, interpretation, preconditions/scope, and citations in verification/*.md.
5. Classify as exactly one:
   - true_positive
   - false_positive_harness
   - false_positive_generator
   - false_positive_expected_model
   - tooling_blocker
   - ambiguous_or_excluded
6. Return a concise report with:
   - exact command and exit code,
   - expected model vs actual result,
   - whether reproduction is stable,
   - whether the input is in scope,
   - classification,
   - recommended patch direction.

Do not patch files. Triage only.
```

The conductor must independently review the subagent's report before patching.

## True Positive Handling

If the subagent classifies a finding as `true_positive` and the conductor agrees:

1. Save a complete artifact:

   ```text
   case.sol or minimized input
   case.json
   settings.json
   expected-model.json
   actual-result.json
   reproduce.txt
   logs/<INV-ID>.test.jsonl
   REPORT.md
   ```

2. Patch the invariant out of the harness/search selection.
3. Add regression coverage for the exclusion mechanism.
4. Rebuild verifier and `soltest`.
5. Rerun reproduction and broad active-set smoke.
6. Mark the invariant as `patched_out_true_positive` in the ledger.
7. Continue with the remaining active IDs.

## False Positive Handling

If the subagent finds a false positive, fix the tooling/harness, not the spec and not compiler behavior.

Common false-positive causes:

- generator produced invalid or out-of-scope input,
- expected model overstates or misreads the invariant,
- oracle compares the wrong field,
- settings matrix includes illegal combinations,
- runtime VM is absent or invalid,
- reproduction command is incomplete,
- artifact came from scheduling metadata rather than executed oracle checks,
- invariant is ambiguous or excluded.

Patch requirements:

1. Make the smallest generic fix in `tools/verification` or its tests.
2. Do not hardcode away a single seed unless the invariant genuinely needs a narrowed precondition.
3. Add or update regression coverage in `test/verification/VerificationTool.cpp`.
4. Rebuild:

   ```sh
   cmake --build build-verification --target invariant-verifier
   cmake --build build-verification --target soltest
   ```

5. Rerun:

   - exact reproduction,
   - targeted verifier batch for the affected invariant,
   - broader active-set smoke run.

6. Do not mark the invariant terminal unless it is later symbolically verified or confirmed true positive and patched out.

## Stopping Condition

Stop only when:

```text
count(patched_out_true_positive) + count(symbolically_verified) == 202
```

and the registry still loads 202 settled invariants.

Final report must include:

- registry hash and Solidity version,
- full list of `patched_out_true_positive` invariants with artifact paths,
- full list/count of `symbolically_verified` invariants,
- any unresolved blockers,
- commands used for the final verification pass,
- confirmation that all 202 settled invariants are terminal,
- caveats about any symbolic bounds or unsupported areas.
