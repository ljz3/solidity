# Harness and tool design

## Tool

`verification/solc_abi_verifier.py` is a dependency-free Python 3 harness.

It consumes or references these specs as its source of truth:

- `verification/specs/03-compiler-invariants.md`
- `verification/specs/04-oracle-design.md`
- `verification/specs/06-technique-selection-matrix.md`

## Modes

- `run --mode smoke`: fixed regressions plus a small deterministic generated corpus.
- `run --mode deep`: larger deterministic generated corpus.
- `mutation`: runs intentional harness-source mutants and requires them to be killed.

## Compiler entry points

The harness uses the built `solc` executable:

- `solc --standard-json` with JSON on stdin.
- `solc --combined-json abi <source>`.
- `solc --abi <source>`.

No in-process compiler harness is added because the selected CLI/API surfaces expose all
required artifacts and process behavior.

## Determinism

- The generated corpus is controlled by `--seed`.
- The default seed is recorded in each JSON report.
- Every failure artifact records exact reproduction commands.

## Artifacts

The tool writes to `verification/artifacts/` by default:

- `reports/abi-verifier-*.json`
- `failures/<case>/input.sol`
- `failures/<case>/standard-json-input.json`
- `failures/<case>/standard-json-output.json`
- `failures/<case>/combined-json-output.json`
- `failures/<case>/abi-output.txt`
- `mutation/mutation-*.json`

## Reduction

Generated cases are intentionally small: smoke cases use single-file interfaces with a
bounded number of declarations, and fixed regression cases are handwritten. The current
tool records the exact generated source and commands needed for replay. A follow-up can add
declaration-level delta reduction if deep runs produce large failing cases.
