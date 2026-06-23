# Stated-spec inventory and ranking

| Rank | Spec source | Behavior area | Risk | Importance | Ambiguity | Testability | Notes |
|---:|---|---|---|---|---|---|---|
| 1 | `docs/abi-spec.rst` | ABI JSON, canonical types, selectors, events, errors | High | High | Low | High | External tools depend on exact interface metadata and selectors. |
| 2 | `docs/using-the-compiler.rst` | Standard JSON, CLI output, `outputSelection`, exit behavior | High | High | Medium | High | Automation relies on stable process and JSON behavior. |
| 3 | `docs/grammar.rst`, `docs/grammar/*.g4` | Parsing and lexical grammar | High | High | Medium | High | Strong parse/no-parse oracle, but broader input space. |
| 4 | `docs/path-resolution.rst` | Imports, remappings, allowed paths | High | High | High | Medium | Security-sensitive; requires filesystem scenario generation. |
| 5 | `docs/internals/optimizer.rst`, `libyul/optimiser/README.md` | Optimizer semantics | High | High | High | Medium | Needs execution or IR equivalence oracle. |
| 6 | `docs/internals/layout_in_storage.rst` | Storage layout | High | High | Medium | High | Good JSON oracle, but has larger type-system surface. |
| 7 | `docs/metadata.rst` | Metadata and bytecode metadata hash | Medium | High | Medium | Medium | Important for verification and explorers; needs bytecode normalization. |
| 8 | `docs/smtchecker.rst` | Model checker diagnostics | Medium | Medium | High | Medium | Solver availability and nondeterminism complicate baseline. |
| 9 | `docs/yul.rst` | Yul syntax and semantics | High | Medium | Medium | Medium | Existing fuzzers cover part of this; execution oracle needed. |
| 10 | `docs/bugs*.json`, breaking-change docs | Compatibility and historical behavior | Medium | Medium | Medium | Medium | Best used for targeted regression replay. |

## First subsystem selection

The first verifier targets ABI JSON and method identifiers because:

- The ABI spec gives concrete, low-ambiguity expected output.
- The standard-JSON and CLI specs expose the same data through independent entry points.
- Selectors can be checked with a small independent Keccak-256 implementation.
- Inputs can stay small and deterministic while covering many compiler frontend paths.
- Harness-source mutants can be killed quickly without rebuilding the compiler.

## Deferred high-value targets

- Import/path resolution should be a follow-up verifier because it is security-sensitive but
  needs many filesystem scenarios and path canonicalization edge cases.
- Storage layout JSON has strong oracles and should be the next artifact verifier after ABI.
- Optimizer/codegen equivalence should use the repository execution framework or evmone-backed
  harnesses rather than a shallow "does not crash" oracle.
