# Runbook and results

## Smoke run

```bash
python3 verification/solc_abi_verifier.py run --solc build-verification/solc/solc --mode smoke --seed 8675309
```

## Deep run

```bash
python3 verification/solc_abi_verifier.py run --solc build-verification/solc/solc --mode deep --seed 8675309 --cases 250
```

## Sanitizer-backed extended run

```bash
cmake -S . -B build-verification-asan -G Ninja -DTESTS=OFF -DCMAKE_BUILD_TYPE=Debug -DSANITIZE=address
cmake --build build-verification-asan --target solc -j 8
python3 verification/solc_abi_verifier.py run --solc build-verification-asan/solc/solc --mode deep --seed 8675309 --cases 250
```

If the repository CMake options differ for a local compiler, use the equivalent ASan/UBSan
flags supported by the local toolchain.

## Mutation validation

```bash
python3 verification/solc_abi_verifier.py mutation --solc build-verification/solc/solc --seed 8675309
```

## Actual results from this goal run

Executed on 2026-06-23 in `/Users/kevin/Desktop/all/personal-coding/oss/solidity`.

Build:

```bash
cmake -S . -B build-verification -G Ninja -DTESTS=ON -DSTRICT_Z3_VERSION=OFF
cmake --build build-verification --target solc soltest -j 8
build-verification/solc/solc --version
```

Compiler under test:

```text
Version: 0.8.36-develop.2026.6.23+commit.8bb8ecae.Darwin.appleclang
```

Baseline ABI JSON tests:

```bash
build-verification/test/soltest --run_test=ABIJson --report_level=short --log_level=error -- --no-semantic-tests
```

Result: passed 42 ABI JSON test cases and 42 assertions. The `--no-semantic-tests`
custom flag was required because `libevmone.dylib` is not installed locally; ABI JSON
tests do not require semantic execution.

Custom verifier smoke:

```bash
python3 verification/solc_abi_verifier.py run --solc build-verification/solc/solc --mode smoke --seed 8675309
```

Result: 11 cases passed, 0 failed, 0 total failures.
Report: `verification/artifacts/reports/abi-verifier-20260623T173457Z.json`.

Custom verifier bounded deep run:

```bash
python3 verification/solc_abi_verifier.py run --solc build-verification/solc/solc --mode deep --seed 8675309 --cases 50
```

Result: 53 cases passed, 0 failed, 0 total failures.
Report: `verification/artifacts/reports/abi-verifier-20260623T173511Z.json`.

Mutation validation:

```bash
python3 verification/solc_abi_verifier.py mutation --solc build-verification/solc/solc --seed 8675309
```

Result: 6 killed, 0 survived.
Report: `verification/artifacts/mutation/mutation-20260623T173503Z.json`.

Killed mutants:

- `uint_alias_not_canonical`: 2 failures.
- `address_payable_not_canonical`: 3 failures.
- `wrong_selector_hash`: 7 failures.
- `omit_event_indexed`: 5 failures.
- `standard_json_nonzero_required`: 1 failure.
- `combined_json_expected_empty`: 7 failures.

## Deviations found

No compiler/spec deviations were found in the smoke or bounded deep ABI verifier runs.

## Assumptions and limits

- The first subsystem is ABI JSON and method identifiers because it has strong repository
  specs and cheap independent oracles.
- The verifier strips `internalType` during comparison because the selected ABI spec
  invariants concern canonical ABI `type`, components, selector signatures, and interface
  JSON fields.
- Generated inputs are small by construction; full delta reduction is deferred.
- Sanitizer-backed execution and compiler-source mutation are documented extended runs but
  were not executed in this goal run.
