# INV-TYPE-009 Counterexample Triage

Invariant: `INV-TYPE-009 - Contract Type Representation And Members`

Spec source: `verification/types-and-values.md`, settled `INV-*` entry at line 75.

Exact spec text: "Every contract `C` defines a type. If `C inherits B`, then `Implicit(C,B)`. Contract values are explicitly convertible to and from `address`; their data representation is identical to `address` and ABI representation is `address`. `Members(C)` are the external functions of `C` plus state variables marked `public`. Contract types support no operators."

Generated/minimized input: `case.sol` declares contract type `D` and contract `C` with direct `D` equality and inequality operations in `eq(D,D)` and `ne(D,D)`.

Expected model: Standard JSON compilation should reject `a == b` and `a != b` because both operands have contract type `D` and the invariant states contract types support no operators.

Actual result: Standard JSON compilation succeeds, emits contracts `C` and `D`, and emits only warnings. Warning `9170` says comparison of contract-typed variables is deprecated and scheduled for removal, which confirms the compiler currently supports the operator.

Reproduction: `./build-verification/solc/solc --standard-json < .invariant-runs/manual-counterexamples/INV-TYPE-009/contract-equality-operator/settings.json`

Classification: true positive. The input is valid Solidity within the invariant scope, reproduction is stable, the expected model follows directly from the settled invariant and cited docs, and the actual compiler observation is a successful compilation rather than a missing dependency, malformed input, unsupported path, nondeterminism, or harness artifact.
