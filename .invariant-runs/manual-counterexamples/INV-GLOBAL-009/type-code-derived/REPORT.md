# INV-GLOBAL-009: Derived Contract Access To Base Contract Bytecode

## Summary

`INV-GLOBAL-009` says `type(C).creationCode` and `type(C).runtimeCode` cannot be accessed in `C` itself or in derived contracts.

The compiler rejects access from the referenced contract itself, but it accepts access from a derived contract to a base contract:

```solidity
// SPDX-License-Identifier: GPL-3.0
pragma solidity >=0.8.0;

contract A {}

contract C is A {
    function f() public pure returns (bytes memory) {
        return type(A).creationCode;
    }
}
```

This compiles successfully with Solidity `0.8.36-develop.2026.6.25+commit.1aa3ec71`.

## Reproduction

```sh
./build-verification/solc/solc --pretty-json --combined-json abi,bin-runtime \
  .invariant-runs/manual-counterexamples/INV-GLOBAL-009/type-code-derived/case.sol
```

Observed result:

- Exit code: `0`
- Error diagnostics: `0`
- Contract `C` ABI is emitted
- Contract `C` runtime bytecode is emitted

An adjacent probe also confirms that `type(A).runtimeCode` compiles from `contract C is A`, and an indirect derived contract can compile `type(A).creationCode`.

## Expected Model

The settled invariant states:

- Source: `verification/globals-and-builtins.md`
- ID: `INV-GLOBAL-009`
- Preconditions/scope: `` `creationCode` and `runtimeCode` cannot be accessed in `C` itself or derived contracts. ``

The cited documentation says, for `type(C).creationCode`, that the property cannot be accessed in the contract itself or any derived contract. It then says the same restriction applies to `type(C).runtimeCode`.

Under the literal reading, `contract C is A` is a derived contract of `A`, so `type(A).creationCode` and `type(A).runtimeCode` should be rejected inside `C`.

## Triage

This is not a false positive against the settled invariant text. The input is valid Solidity, the call site is in a derived contract of the referenced type, and the compiler observation is stable.

However, the issue should not be reported as a circular bytecode generation bug. A separate investigation in `.invariant-runs/subagent-circular-bytecode/REPORT.md` found:

- Derived-to-base access creates only a one-way bytecode dependency: `Derived -> Base`.
- No actual circular bytecode reference is emitted for accepted cases.
- Reachable reverse dependencies, such as `Base -> Derived`, are rejected with `TypeError 7813`.
- Unreachable reverse dependencies are not emitted and therefore do not form cycles.

So the most accurate classification is a documentation/spec mismatch: the compiler appears to enforce the narrower safety property, "do not emit circular bytecode dependencies," while the documentation and invariant state the broader rule, "no access from any derived contract."

## Impact

The accepted compiler behavior does not appear to create invalid bytecode by itself. It embeds base contract creation/runtime bytecode into the derived contract bytecode, which is a one-way dependency.

The practical impact is that documentation, verification specs, and tooling built from those specs may reject valid compiler behavior or report a compiler violation where the implementation is intentionally allowing a safe case.

## Recommended Fix

Preferred fix: update the documentation and verification invariant to describe the actual circular-dependency rule instead of forbidding all derived-contract access.

Suggested wording:

```text
type(C).creationCode and type(C).runtimeCode cannot be accessed from code whose
emitted bytecode would create a circular bytecode dependency involving C. In
particular, direct access from C itself is rejected. Access from a derived
contract to a base contract is allowed when it only creates a one-way dependency
from the derived contract bytecode to the base contract bytecode.
```

Concrete changes:

- Update `docs/units-and-global-variables.rst` in the `type(C).creationCode` and `type(C).runtimeCode` descriptions.
- Update `verification/globals-and-builtins.md` for `INV-GLOBAL-009` so the preconditions/scope matches the circular-dependency rule.
- Update verifier expectations so derived-to-base access is not treated as a counterexample.
- Add regression coverage for both sides of the rule:
  - Allowed: `contract Derived is Base { return type(Base).creationCode; }`
  - Allowed: `contract Derived is Base { return type(Base).runtimeCode; }`
  - Rejected: direct self-access `type(Self).creationCode`
  - Rejected: reachable inherited or mutual access that creates a bytecode cycle

Alternative fix: if the documentation intentionally defines a stricter language rule, add a semantic compiler check that rejects `type(Base).creationCode` and `type(Base).runtimeCode` from any derived contract of `Base`, even when the dependency is one-way. This is not recommended unless the language designers explicitly want the broader restriction, because it would reject currently compilable code that does not appear to create circular bytecode.

