# Solidity Documentation Invariant Extraction

This directory contains formal invariants extracted from the Solidity documentation under `./docs/**`. The extraction excludes tests, scripts, build artifacts, generated artifacts, benchmarks, fixtures, and release-process material. Each settled invariant is cited to documentation by both section heading and line reference.

## Files

- `abi.md`: ABI selectors, encoding, event topics, error data, ABI JSON, strict mode, packed mode, and ABI helper equivalences.
- `types-and-values.md`: value types, literals, conversions, function types, reference data locations, arrays, mappings, operators, and `delete`.
- `control-flow-and-errors.md`: internal/external calls, contract creation, evaluation guarantees, defaults, scoping, checked/unchecked arithmetic, exceptions, `require`, `revert`, and `try`/`catch`.
- `contracts-and-inheritance.md`: visibility, getters, mutability, special functions, custom errors, constants/immutables, interfaces, libraries, modifiers, `using for`, overriding, constructors, and inheritance linearization.
- `source-units-and-imports.md`: SPDX metadata, pragmas, import forms, virtual filesystem identity, callbacks, direct/relative import resolution, CLI normalization, allowed paths, remappings, and URL import handling.
- `storage-memory-layout.md`: storage packing, inheritance layout, custom layout bases, mappings and dynamic arrays, `bytes`/`string` storage, layout JSON, memory, calldata, and transient storage.
- `yul.md`: Yul syntax, literals, assignment, switch/loop restrictions, scoping, no implicit conversions, and formal evaluation rules.
- `globals-and-builtins.md`: Ether/time units, math/hash/signature built-ins, `erc7201`, and `type(...)` introspection.
- `compiler-metadata-optimizer.md`: contract metadata, bytecode metadata encoding, and selected optimizer transformation invariants.
- `ambiguities.md`: underspecified, ambiguous, version-dependent, or conflict-prone documentation statements that were not presented as settled invariants.

## Identifier Prefixes

- `INV-ABI-*`: ABI invariants.
- `INV-TYPE-*`: type and value invariants.
- `INV-CALL-*`: control-flow, call, and error invariants.
- `INV-CONTRACT-*`: contract, inheritance, library, interface, and mutability invariants.
- `INV-SRC-*`: source-unit and import-resolution invariants.
- `INV-LAYOUT-*`: storage, transient storage, memory, and calldata layout invariants.
- `INV-YUL-*`: Yul invariants.
- `INV-GLOBAL-*`: unit/global built-in invariants.
- `INV-COMP-*`: compiler metadata and optimizer invariants.
- `AMB-*`: ambiguities, conflicts, and non-settled statements.

## Scope

The invariants state only behavior directly supported by the documentation citations. Version-dependent facts are either scoped explicitly in the invariant or moved to `ambiguities.md`. No invariant is based on tests, compiler source code, build scripts, fixtures, or undocumented behavior.
