# Oracle design

## Independent expected ABI model

The verifier generates small Solidity interfaces/contracts from an internal ABI model.
The model knows the selected Solidity type spellings and their documented ABI canonical
forms. It predicts ABI JSON entries without consulting the compiler.

The model covers:

- Elementary integer aliases and sized integers.
- `bool`, `address`, `address payable`, `bytes<M>`, `bytes`, and `string`.
- Dynamic and fixed arrays.
- Events with indexed and non-indexed fields, including anonymous events.
- Custom errors.
- Struct/tuple components in a fixed regression case.
- Constructor, receive, and fallback entries in a fixed regression case.

## Independent selector oracle

Function selectors are computed using an embedded Keccak-256 implementation with the
legacy Keccak padding used by Ethereum. The verifier checks known test vectors before
running cases.

This avoids using `solc --hashes` as the selector oracle.

## Differential compiler-interface oracle

For each successful source:

- Compile through standard JSON and read `contracts[file][contract].abi`.
- Compile through `--combined-json abi` and compare normalized ABI entries.
- Compile through `--abi` and compare normalized ABI entries.

The implementations share some compiler internals, so this is not the only oracle. It
mainly validates interface routing and output formatting against `docs/using-the-compiler.rst`.

## Metamorphic oracle

The verifier recompiles selected cases after adding comments and whitespace. ABI and
method identifiers must remain unchanged.

## Regression replay

The verifier has deterministic fixed cases plus seeded generated cases. Failures are
written under `verification/artifacts/` with source files, standard-JSON input, raw
outputs, and reproduction commands.

## Crash oracle

"Does not crash" is used only as a narrow compiler-process invariant. It is never the
only oracle for valid ABI cases.
