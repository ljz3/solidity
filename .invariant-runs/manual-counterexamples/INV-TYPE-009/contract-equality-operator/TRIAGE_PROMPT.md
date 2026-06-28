# Prompt: Triage INV-TYPE-009 Contract-Type Comparison

You are working in the Solidity repository at `/Users/kevinli/Desktop/All/PersonalCoding/test-generator/solidity`.

Investigate and triage a suspected true counterexample to the settled invariant `INV-TYPE-009 - Contract Type Representation And Members`.

## Issue Summary

The settled invariant says contract types support no operators, but the compiler currently accepts direct equality and inequality comparisons between values of contract type.

Spec source:

- `verification/types-and-values.md`, `INV-TYPE-009`
- Cited docs: `docs/types/value-types.rst`, section `Contract Types`

Relevant settled invariant text:

> Every contract `C` defines a type. If `C inherits B`, then `Implicit(C,B)`. Contract values are explicitly convertible to and from `address`; their data representation is identical to `address` and ABI representation is `address`. `Members(C)` are the external functions of `C` plus state variables marked `public`. Contract types support no operators.

## Counterexample Artifact

Artifact directory:

```sh
.invariant-runs/manual-counterexamples/INV-TYPE-009/contract-equality-operator
```

Minimized source:

```solidity
// SPDX-License-Identifier: GPL-3.0
pragma solidity >=0.8.0;

contract D {}

contract C {
    function eq(D a, D b) public pure returns (bool) {
        return a == b;
    }

    function ne(D a, D b) public pure returns (bool) {
        return a != b;
    }
}
```

Reproduction command:

```sh
./build-verification/solc/solc --standard-json < .invariant-runs/manual-counterexamples/INV-TYPE-009/contract-equality-operator/settings.json
```

Expected result from the invariant:

- Compilation should reject `a == b` and `a != b` because both operands have contract type `D`.

Observed result:

- Compilation succeeds.
- Contracts `C` and `D` are emitted.
- The compiler emits warning `9170` twice:
  `Comparison of variables of contract type is deprecated and scheduled for removal. Use an explicit cast to address type and compare the addresses instead.`

## Triage Tasks

1. Reproduce the finding from the artifact command above.
2. Confirm the current registry entry with:

   ```sh
   ./build-verification/tools/invariant-verifier show INV-TYPE-009 --verification-dir verification --cmake CMakeLists.txt --artifact-root .invariant-runs
   ./build-verification/tools/invariant-verifier strategy INV-TYPE-009 --verification-dir verification --cmake CMakeLists.txt --artifact-root .invariant-runs
   ```

3. Compare the behavior against:

   ```sh
   sed -n '68,82p' verification/types-and-values.md
   sed -n '392,428p' docs/types/value-types.rst
   ```

4. Decide whether the compiler behavior is:

   - a compiler/documentation mismatch,
   - an intentionally grandfathered deprecated behavior that should narrow the invariant scope,
   - or a verification/spec false positive.

5. Inspect compiler diagnostics and type-checking code for contract-type comparisons. Search terms that may help:

   ```sh
   rg -n "Comparison of variables of contract type|9170|contract type.*deprecated|deprecated.*contract" libsolidity test
   rg -n "operator ==|operator !=" libsolidity/analysis libsolidity/ast libsolidity/codegen
   ```

6. Check whether other operators on contract types are rejected, and whether only `==` and `!=` are accepted.
7. Check whether comparisons are accepted for:

   - same contract type,
   - base and derived contract types,
   - unrelated contract types,
   - contract type versus `address`,
   - contract type versus `address payable`.

8. Decide what should happen next:

   - If compiler behavior should change, propose or implement a compiler fix and add regression tests.
   - If the docs/spec should acknowledge deprecated equality/inequality, propose the smallest spec/doc/invariant wording change.
   - If the verifier should generate this case, add generic coverage to the `INV-TYPE-009` oracle so this cannot be missed again.

## Evidence Requirements

Your triage report should include:

- exact compiler command and exit code,
- emitted diagnostics,
- whether bytecode/ABI is emitted,
- the exact spec/doc lines used,
- classification,
- why it is or is not a false positive,
- recommended patch direction,
- any regression tests added or proposed.

Do not stop at the first reproduction. Confirm whether this is limited to deprecated equality/inequality or broader contract-type operator support.
