# Technique-selection matrix

| Spec/invariant | Testing method | Tool implementation | Runtime cost | Expected confidence | Mutation evidence |
|---|---|---|---|---|---|
| `ABI-001` to `ABI-008` | Model-based regression and seeded generation | Generate interfaces/contracts from ABI model, compare compiler ABI JSON to expected normalized entries | Low | High for covered ABI shapes | `omit_event_indexed`, `uint_alias_not_canonical`, `constructor_named` |
| `SEL-001` to `SEL-003` | Independent oracle | Embedded Keccak-256 selector calculation compared to `evm.methodIdentifiers` | Low | High for generated function signatures | `wrong_selector_hash` |
| `SEL-004` | Metamorphic testing | Recompile comment/whitespace variants and compare ABI/method IDs | Low | Medium | `skip_metamorphic` would survive until added as a compiler-source mutant |
| `JSON-001` to `JSON-003` | API behavior regression | Run standard JSON through stdin; assert JSON stdout and expected process behavior | Low | Medium | `standard_json_nonzero_required` |
| `CLI-001` to `CLI-002` | Differential testing | Compare standard JSON with `--combined-json abi` and `--abi` text output | Low | Medium-high for output routing | `skip_cli_diff` |
| `CRASH-001` | Crash and timeout detection | Subprocess timeout, return-code, stderr/stdout, JSON parse checks | Low | Medium | Killed by injected harness mutants only indirectly |
| `REPRO-001` | Regression replay | Write source/input/output artifacts and exact commands | Low | Medium | `no_repro_command` planned, not enabled by default |
| Broader ABI grammar | Fuzzing subset | Seeded random declarations from a bounded ABI type grammar | Low in smoke, medium in deep | Medium | Kills canonicalization and selector mutants |
| Corpus minimization | Reduction subset | Declaration-level shrink on generated modeled cases | Low when failures occur | Medium | Not mutation-tested in smoke |
| Sanitizer-backed execution | Excluded from default | Use ASan/UBSan build of `solc` with same tool in extended runs | High build cost | High for memory safety | Planned extended command |
| Symbolic execution | Excluded | Not used for metadata invariants | High setup cost | Low incremental value here | Documented exclusion |
| Formal verification | Excluded | No formal model needed for JSON metadata projection | High setup cost | Low incremental value here | Documented exclusion |
