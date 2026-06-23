# Solidity compiler verification

This directory contains a focused compiler-behavior verifier built from repository specs.

The first target subsystem is ABI interface JSON and method identifiers exposed through
`solc --standard-json`, `solc --combined-json abi`, and `solc --abi`. The tool tests
compiler output against the ABI and compiler-interface specifications, not against
runtime behavior of user programs.

Primary entry point:

```bash
python3 verification/solc_abi_verifier.py run --solc build-verification/solc/solc --mode smoke
```

Specs are in `verification/specs/`. Generated cases, crash inputs, minimized reproducers,
reports, and mutation results are written under `verification/artifacts/`.
