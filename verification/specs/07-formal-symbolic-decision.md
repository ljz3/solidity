# Formal and symbolic analysis decision

## Decision

Do not use symbolic execution or formal verification for the first ABI metadata verifier.

## Rationale

The selected properties are deterministic metadata projection and selector invariants:

- ABI JSON field presence and canonical types.
- Keccak-based method identifiers.
- CLI and standard-JSON output consistency.
- Process behavior for standard JSON.

These properties have exact, cheaper oracles in a generated expected-output model plus an
independent Keccak implementation. Symbolic execution would mostly explore user-program
logic or runtime paths that are not the target of this verifier.

## Compiler-focused formal follow-ups

Formal or symbolic methods could strengthen later verifier targets:

- Optimizer equivalence for small Yul fragments, if paired with an interpreter or SMT
  encoding of Yul/EVM semantics.
- Path-resolution security policies, if modeled as filesystem path constraints.
- Storage layout constraints, if modeled over declaration/type combinations.

Those are deferred because they do not efficiently strengthen ABI JSON validation.
