# Custom Verification Tooling Plan

## Summary

Build an in-repository verification toolchain for the settled documentation invariants in `verification/*.md`. The tool targets the current checkout, Solidity `0.8.36`, verified from `CMakeLists.txt` by `set(PROJECT_VERSION "0.8.36")`.

The tool must parse every settled `INV-*` entry from `verification/*.md`, ignore `verification/ambiguities.md` entirely, and produce a registry that preserves each invariant's ID, title, source file, formal statement, interpretation, preconditions/scope, and citations. Every invariant is registered as an executable property test with a deterministic generator, class-level oracle family, priority, settings matrix, and runtime/static requirements. Every selected runtime invariant requires a configured VM path through `--vm` or `ETH_EVMONE`.

The implementation is an executable invariant runner, not only a descriptor generator. `invariant-verifier test` runs generated pass/fail property cases for selected invariants, writes per-invariant logs, emits reports under `.invariant-runs/<run-id>/`, and records counterexamples with generated input, settings, expected model, actual result, and reproduce command. Tests added to the repository should remain generic and should validate registry coverage, absence of placeholder/unsupported oracles, reproducible seeded generation, deterministic settings enumeration, priority scheduling, artifact writing, CLI/MCP schema, and runtime VM configuration errors.

## Invariant Inventory

The registry loader reads all markdown files in `verification/` except `verification/ambiguities.md`, extracts headings of the form `### INV-... - ...`, and requires the following bullet fields below each heading:

- `Formal statement`
- `Interpretation`
- `Preconditions/scope`
- `Citations`

The loader must reject duplicate IDs, missing fields, unknown ID prefixes, and any attempt to load `AMB-*` entries or `verification/ambiguities.md`.

Inventory by source:

| Source file | Settled invariant IDs | Count |
|---|---:|---:|
| `verification/abi.md` | `INV-ABI-001` through `INV-ABI-023` | 23 |
| `verification/compiler-metadata-optimizer.md` | `INV-COMP-001` through `INV-COMP-013` | 13 |
| `verification/contracts-and-inheritance.md` | `INV-CONTRACT-001` through `INV-CONTRACT-043` | 43 |
| `verification/control-flow-and-errors.md` | `INV-CALL-001` through `INV-CALL-020` | 20 |
| `verification/globals-and-builtins.md` | `INV-GLOBAL-001`, `INV-GLOBAL-002`, `INV-GLOBAL-005` through `INV-GLOBAL-011` | 9 |
| `verification/source-units-and-imports.md` | `INV-SRC-001` through `INV-SRC-021` | 21 |
| `verification/storage-memory-layout.md` | `INV-LAYOUT-001` through `INV-LAYOUT-022` | 22 |
| `verification/types-and-values.md` | `INV-TYPE-001` through `INV-TYPE-034` | 34 |
| `verification/yul.md` | `INV-YUL-001` through `INV-YUL-017` | 17 |

Total settled invariant count: 202.

Coverage manifest and planned classification:

| IDs | Class | Symbolic-first strategy | Fuzz fallback |
|---|---|---|---|
| `INV-ABI-001..003`, `INV-ABI-005..012`, `INV-ABI-020`, `INV-ABI-022` | ABI encoding algebra | SMT byte-vector/integer obligations for selectors, lengths, offsets, padding, and helper equivalences, backed by compiler ABI type canonicalization | ABI/protobuf generator exercising `abi.encode`, call payloads, returns, strict offsets, and helper calls |
| `INV-ABI-004`, `INV-ABI-013` | ABI type projection | Frontend type-system obligation over ABI canonical type projection and dynamic/static classification | Solidity source generator over structs, arrays, enums, contracts, UDVTs, and ABI-visible signatures |
| `INV-ABI-014..016`, `INV-ABI-023` | Event/error wire format | Compiler-output and SMT obligations for topic positions, selectors, indexed hashing shape, and custom error payload form | Runtime harness generating events/reverts and comparing logs/revert data to generic ABI formulas |
| `INV-ABI-017..019` | ABI JSON schema | CompilerOutputObligation over ABI JSON field presence, shape, tuple components, and special function forms | Standard JSON fuzzing with ABI JSON schema checker |
| `INV-ABI-021` | Packed encoding | Bounded SMT obligations for in-place and array element packing where supported | `abi.encodePacked` fuzzing with generated direct args, arrays, strings, and bytes |
| `INV-COMP-001..007` | Metadata and CBOR | CompilerOutputObligation over metadata JSON, canonical formatting, bytecode suffix, trailer length, options, and optimizer-runs bounds | Compiler settings/source mutation fuzzing for metadata, no-CBOR, path/whitespace sensitivity, and CBOR suffix parsing |
| `INV-COMP-008`, `INV-COMP-010`, `INV-COMP-011`, `INV-COMP-013` | Yul optimizer structural contracts | Direct Yul AST pass obligations for uniqueness, normal form, removal scope, and retained side effects | Yul protobuf-mutator fuzzing through optimizer pass pipelines with structural post-pass oracles |
| `INV-COMP-009`, `INV-COMP-012` | Yul optimizer semantic/store contracts | Yul optimizer SMT equivalence or store-state obligation after documented prerequisites | Differential Yul optimization fuzzing using existing strict-assembly optimizer patterns |
| `INV-CONTRACT-001..004` | Visibility and getters | FrontendStaticObligation over symbol visibility, generated getter signatures, and internal/external lookup | Solidity source generator over state variables, arrays, structs, and getter access forms |
| `INV-CONTRACT-005..006` | Mutability restrictions | FrontendStaticObligation plus IR/staticcall obligation for state read/write and call restrictions | Mutability-focused source fuzzing with storage, transient storage, events, calls, assembly, and globals |
| `INV-CONTRACT-007..008` | Receive/fallback shape and dispatch | FrontendStaticObligation for declaration shape plus execution obligation for dispatch cases | Runtime fuzzing over calldata/value combinations and special-function declarations |
| `INV-CONTRACT-009..010` | Overload rules | FrontendStaticObligation for ABI collision and unique overload resolution | Source fuzzing over overload sets, implicit conversions, and ABI-equivalent types |
| `INV-CONTRACT-011..012` | Custom errors | FrontendStaticObligation for declaration/inheritance/construction sites plus execution obligation for external catch boundary | Source/runtime fuzzing over custom error declarations, `require`, `revert`, and external calls |
| `INV-CONTRACT-013..015` | Constants and immutables | CompilerOutputObligation for storage exclusion and immutable patching plus frontend constant-expression obligation | Source/settings fuzzing over constants, immutables, constructor paths, and storage layout output |
| `INV-CONTRACT-016..017` | Interfaces | FrontendStaticObligation for interface restrictions and virtuality | Source fuzzing over interface inheritance and implementation chains |
| `INV-CONTRACT-018..021`, `INV-CONTRACT-043` | Libraries | CompilerOutputObligation and execution obligation for `DELEGATECALL`, internal inclusion, selector convention, restrictions, and copy boundaries | Library-call fuzzing using generated libraries, storage refs, memory/value receivers, and `using for` syntax |
| `INV-CONTRACT-022..028`, `INV-CONTRACT-031..033` | Inheritance and overriding | FrontendStaticObligation over C3 linearization, override eligibility, specifiers, shadowing, same-name exceptions, and dynamic dispatch targets | Source fuzzing over inheritance DAGs, base ordering, virtual/override chains, and public variable overrides |
| `INV-CONTRACT-029..030`, `INV-CONTRACT-034..035` | Constructors and abstract contracts | FrontendStaticObligation plus CompilerOutputObligation for initialization, runtime-code exclusion, constructor argument completeness, uniqueness, and abstract instantiation | Source/runtime fuzzing over constructor graphs and creation expressions |
| `INV-CONTRACT-036..039` | Modifiers | FrontendStaticObligation for modifier inheritance/visibility plus execution obligation for placeholder insertion, evaluation order, and return flow | Source/runtime fuzzing over modifier stacks, placeholders, returns, and explicit arguments |
| `INV-CONTRACT-040..042` | `using for` | FrontendStaticObligation for attachment, function-list/operator rules, lexical scope, and global extension | Source fuzzing over file/contract scopes, libraries, free functions, UDVT operators, and `global` |
| `INV-CALL-001..003` | Internal/external calls | CompilerOutputObligation and execution obligation for jump vs message call behavior and memory copying | Runtime fuzzing over internal calls, `this` calls, cross-contract calls, and argument locations |
| `INV-CALL-004..005` | Named calls and creation availability | FrontendStaticObligation over named parameter matching and known creation targets | Source fuzzing over named arguments and contract creation dependencies |
| `INV-CALL-006..007` | Contract creation semantics | ExecutionSMTObligation for creation failure/value/salt inputs where modelable | Runtime fuzzing over `new`, value, salt, constructor args, and creation failures |
| `INV-CALL-008`, `INV-CALL-010..011`, `INV-CALL-015`, `INV-CALL-017..018` | Evaluation, scoping, unchecked, require, try target | FrontendStaticObligation plus execution obligation for statement order, lexical unchecked scope, eager `require`, side-effect equivalence boundaries, and try target restrictions | Source/runtime fuzzing over side effects, boolean short-circuiting, unchecked blocks, require/revert arguments, and `try` targets |
| `INV-CALL-009` | Default values | SMT obligation over `default(T)` plus compiler initialization checks | Runtime fuzzing over declarations, storage/memory/default returns, enums, arrays, bytes, and strings |
| `INV-CALL-012..014`, `INV-CALL-016`, `INV-CALL-019..020` | Exceptions and error dispatch | ExecutionSMTObligation for revert atomicity, bubbling, panic codes, revert payloads, catch dispatch, and try success/catch effects | Runtime fuzzing over reverts, panics, low-level calls, `try/catch`, and state changes |
| `INV-GLOBAL-001..002` | Unit suffixes | AlgebraicSMTObligation over literal multipliers | Source fuzzing over unit-suffixed literals and type conversions |
| `INV-GLOBAL-005` | `addmod` and `mulmod` | SMT integer obligation over arbitrary-precision intermediate arithmetic and `k != 0` assertion | Runtime fuzzing over boundary operands and zero modulus |
| `INV-GLOBAL-006..007` | Hash and signature built-ins | Frontend/static type obligation; crypto result semantics handled concretely | Runtime fuzzing over built-in call types, precompile-backed behavior, and zero-address ecrecover failures |
| `INV-GLOBAL-008` | `erc7201` formula | AlgebraicSMTObligation for mask/offset shape with concrete Keccak delegated | Fuzzing over string IDs comparing compiler built-in output to generic formula implementation |
| `INV-GLOBAL-009..011` | `type(...)` introspection | CompilerOutputObligation and frontend type obligation for names, code values, interface ID, and integer bounds | Source/runtime fuzzing over contracts, interfaces, inherited functions, and integer type families |
| `INV-SRC-001..004` | SPDX and pragmas | FrontendStaticObligation over metadata inclusion, file-local pragmas, version check, and ABI coder scope | Standard JSON/source-unit fuzzing over multi-file pragma and metadata combinations |
| `INV-SRC-005..007` | Import symbol semantics | FrontendStaticObligation over global namespace import-all, namespace import, and selective aliasing | Source-unit graph fuzzing over imported/exported globals and aliases |
| `INV-SRC-008..013` | VFS and import resolution | Algebraic path-resolution obligation over VFS identity, callback failure, Standard JSON keys, direct/relative classification, and relative algorithm | Standard JSON/import-path fuzzing over source unit names, callback outcomes, direct paths, and relative paths |
| `INV-SRC-014..017` | CLI/HFL paths | Algebraic path/loader obligation over base/include order, CLI normalization/stripping, and allowed paths | Host-filesystem loader fuzzing in temporary directories with generated base/include/allow-path settings |
| `INV-SRC-018..020` | Remappings | Algebraic remapping obligation for match, domain limitation, and priority | Import-resolution fuzzing over remapping lists, contexts, prefixes, targets, and order |
| `INV-SRC-021` | URL imports | Loader obligation for URL prefix treatment and `file://` stripping | Import-path fuzzing over URL-like names and HFL behavior |
| `INV-LAYOUT-001..006` | Static, transient, and custom storage layout | CompilerOutputObligation plus SMT layout arithmetic for independent storage spaces, packing, inheritance order, and `layout at` base | Source/settings fuzzing over state variables, transient variables, inheritance, custom bases, and layout JSON |
| `INV-LAYOUT-007..011` | Dynamic storage, mappings, bytes, strings | AlgebraicSMTObligation over slot formulas, key encoding, nested arrays, and short/long encodings | Runtime/layout fuzzing over dynamic arrays, mappings, bytes/string lengths, and storage reads |
| `INV-LAYOUT-012..013` | Layout stability and JSON shape | CompilerOutputObligation over exposed layout JSON top-level shape and storage interface classification | Standard JSON output fuzzing with schema checker |
| `INV-LAYOUT-014..018` | Memory and calldata layout | ExecutionSMTObligation for reserved regions, monotonic allocation, memory arrays, calldata ABI layout, and constructor args | Runtime fuzzing over memory allocations, arrays, calldata, and constructor argument placement |
| `INV-LAYOUT-019..022` | Transient storage runtime | ExecutionSMTObligation for lifetime, ownership, mutability, and revert where EVM `cancun` is enabled | Runtime fuzzing over `TLOAD`/`TSTORE`, call modes, static calls, reverts, and transaction boundaries |
| `INV-TYPE-001..007` | Primitive value types and integer operators | AlgebraicSMTObligation over ranges, checked arithmetic, shifts, division, modulo, exponentiation typing, and panic conditions | Runtime/source fuzzing over integer families, checked/unchecked blocks, and boundary values |
| `INV-TYPE-008..009` | Address and contract types | FrontendStaticObligation over conversions, contract inheritance convertibility, ABI/address representation, and members | Source fuzzing over payable conversions, contract values, members, and address casts |
| `INV-TYPE-010`, `INV-TYPE-022..027` | Fixed bytes, arrays, bytes/string, memory arrays, slices | FrontendStaticObligation plus ExecutionSMTObligation for indexing, lengths, bounds, allocation, and slice semantics | Source/runtime fuzzing over array kinds, bytesN, slices, lengths, resizing, and out-of-bounds behavior |
| `INV-TYPE-011..015` | Literals | FrontendStaticObligation over literal parsing, precision, underscores, string/unicode/hex domains, and conversions | Lexer/parser/source fuzzing over numeric, string, unicode, and hex literal forms |
| `INV-TYPE-016..019` | Enums, UDVTs, and function types | FrontendStaticObligation plus execution obligation for enum panics and uninitialized internal function panics | Source/runtime fuzzing over enum bounds, UDVT operations, function values, deletes, and ABI encoding |
| `INV-TYPE-020..021` | Reference data locations and alias/copy | FrontendStaticObligation plus ExecutionSMTObligation for copy vs alias behavior | Runtime fuzzing over storage/memory/calldata assignments and mutations |
| `INV-TYPE-028..030` | Mappings | FrontendStaticObligation plus storage formula obligation for key restrictions, defaults, non-enumerability, and storage-only location | Source/runtime fuzzing over key/value types, public interfaces, nested structs/arrays, and mapping accesses |
| `INV-TYPE-031..033` | Operators, ternary, delete | FrontendStaticObligation plus execution obligation for common type, selective ternary evaluation, and delete effects | Source/runtime fuzzing over operators, side effects, branch selection, and delete targets |
| `INV-TYPE-034` | Fixed point limitation | FrontendStaticObligation over fixed/ufixed declaration and assignment rejection | Source fuzzing over fixed-point declarations and attempted assignments/conversions |
| `INV-YUL-001..004` | Yul syntax and literals | Frontend/Yul parser obligation and SMT literal word obligation | Yul protobuf-mutator fuzzing over blocks, identifiers, numeric/string/hex literals |
| `INV-YUL-005..006` | Yul declarations and assignment | Frontend/Yul static obligation over initialization, arity, type matching, and distinct LHS variables | Yul fuzzing over declarations, multi-assignments, function returns, and stack-slot scopes |
| `INV-YUL-007..009` | Yul control flow | Yul static obligation and formal control-mode obligation for switch, loops, break, and continue | Yul fuzzing over switches, loop parts, and invalid/valid control placement |
| `INV-YUL-010..013` | Yul scoping, closures, value counts, type conversion | Yul static obligation over visibility, no closures, shadowing, expression value counts, and exact type matching | Yul fuzzing over nested functions, declarations, value-returning expressions, and typed dialects |
| `INV-YUL-014..017` | Yul formal evaluation | AlgebraicSMTObligation over formal block, statement, function-call, and conditional evaluation rules | Yul interpreter/differential fuzzing over statement modes, function call argument order, and conditional side effects |

## Architecture

Add a new tooling area under `tools/verification/` with these components:

| Component | Decision |
|---|---|
| `registry_loader` | C++ markdown parser that produces `registry.json` and `registry.snapshot.json`; it validates the 202-entry invariant set and records source line numbers as non-authoritative metadata. |
| `classifier` | Rule-based classifier keyed by invariant ID ranges and prefixes from the coverage manifest above; no LLM inference is used at runtime. |
| `obligation_builder` | Factory producing one symbolic obligation for each invariant before any fuzzing is scheduled. |
| `symbolic_runner` | In-process runner linked to `libsmtutil` and `libsolidity/formal`; emits SMT-LIB queries, model-checker settings, solver result, timeout status, and proof/counterexample artifacts. |
| `fuzz_runner` | LibFuzzer-compatible harness launcher reusing `test/tools/ossfuzz` generator, protobuf-mutator, dictionary, and minimization patterns; it runs generic class-level fuzzers. |
| `compiler_cache` | Content-addressed cache for parsed ASTs, semantic analysis, IR/Yul, ABI JSON, metadata JSON, storage layout JSON, bytecode, and execution harness binaries. |
| `artifact_store` | Directory store at `.invariant-runs/<run-id>/` with registry snapshot, job metadata, logs, queries, minimized inputs, coverage, and counterexamples. |
| `reporter` | Produces JSON and markdown run summaries grouped by invariant, class, strategy, status, and changed compiler subsystem. |
| `mcp_server` | Local stdio MCP server that exposes conductor tools and delegates work to the C++ backend. |

Status model for each invariant:

| Status | Meaning |
|---|---|
| `registered` | Loaded from settled markdown and validated. |
| `symbolic_queued` | Symbolic-first obligation has been generated. |
| `symbolic_proved` | Solver/compiler obligation proved the property for the modeled scope. |
| `symbolic_counterexample` | Symbolic job produced a concrete or model-level violation. |
| `symbolic_inconclusive` | Unsupported, incomplete, unknown, or timeout. |
| `fuzz_queued` | Fuzz fallback scheduled because symbolic was not decisive or because additional confidence was requested. |
| `fuzz_counterexample` | Fuzzer found a minimized violation. |
| `fuzz_no_findings` | Fuzz budget exhausted without a finding. |
| `blocked_by_tooling` | Tooling failure unrelated to invariant truth. |

Default symbolic timeouts:

- Static/frontend/compiler-output obligations: 10 seconds per invariant.
- Algebraic SMT obligations: 30 seconds per invariant.
- BMC obligations: 60 seconds per invariant.
- CHC obligations: 120 seconds per invariant.

Default fuzzing budgets:

- Smoke mode: 60 seconds per class.
- Local confidence mode: 15 minutes per class.
- Overnight mode: 8 hours total, scheduled by priority and coverage novelty.

## Symbolic Execution Strategy

Every invariant must receive one symbolic-first attempt. The attempt can prove, find a counterexample, or explain why the symbolic model is unsupported, incomplete, inconclusive, or timed out. Only after that record exists may fallback fuzzing be launched, except for aggregate smoke runs that internally create symbolic attempt records first.

Use these obligation builders:

| Builder | Implementation target | Used for |
|---|---|---|
| `FrontendStaticObligation` | `libsolidity` parser, AST, name/type resolver, semantic analysis, import resolver, and Yul parser | Syntax, typing, visibility, mutability, inheritance, imports, mappings, literals, Yul restrictions |
| `AlgebraicSMTObligation` | `libsmtutil` sorts, expressions, `SMTLib2Context`, `SMTPortfolio`, and solver interfaces | ABI offsets, integer ranges, units, storage formulas, memory/calldata formulas, path/remapping algorithms, formal Yul rules |
| `ExecutionSMTObligation` | `libsolidity/formal` `BMC`, `CHC`, `SMTEncoder`, `SymbolicState`, `ArraySlicePredicate`, Z3/CVC5/SMT-LIB interfaces | Runtime arithmetic, bounds, panics, calls, reverts, try/catch, modifiers, constructors, transient storage |
| `CompilerOutputObligation` | Compiler standard JSON path, metadata output, ABI output, storage/transient layout output, Yul IR, bytecode metadata | ABI JSON, metadata, CBOR trailers, storage layout JSON, constants/immutables, code availability |
| `YulOptimizerObligation` | Yul optimizer pass APIs used by the compiler and existing optimizer test infrastructure | Disambiguator, FunctionHoister, FunctionGrouper, DeadCodeEliminator, EqualStoreEliminator, UnusedPruner |

Solver decision:

- Use existing repo-supported solver interfaces only.
- Prefer Z3 where configured by the current build because the repo already carries Z3 model-checker integration and strict tested-version configuration.
- Use CVC5 for BMC-style obligations only when it is already enabled by the build.
- Use SMT-LIB query emission for all solver-backed jobs, even when no solver is available; no external symbolic execution framework is introduced.

Modeling decisions:

- Keccak, SHA-256, RIPEMD-160, and ECDSA recovery are modeled symbolically only for type, size, selector, and structural obligations. Concrete cryptographic equality is handled by fuzz/runtime jobs.
- Filesystem import and path rules are modeled as string/list algebra for symbolic obligations; platform-specific path behavior is handled by host-loader fuzzing in temporary directories.
- Heap and dynamic data structures are bounded in BMC jobs by generated size limits. Any proof outside the bound is reported as bounded only; fallback fuzzing remains scheduled unless the invariant is purely static.
- Optimizer semantic equivalence uses in-repo Yul semantics and differential obligations where direct full equivalence is not tractable.

## Fuzzing Fallback Strategy

Fuzzing is coverage-guided and class-level. It must never rely on invariant-specific hand-written fixtures. It reuses and extends the in-repo `test/tools/ossfuzz` architecture:

- `solProto.proto`, `protoToSol`, `SolidityGenerator`, and `SolidityCustomMutatorInterface` for Solidity sources.
- `yulProto.proto`, `protoToYul`, `YulProtoMutator`, and strict-assembly dictionaries for Yul.
- `abiV2Proto.proto`, `protoToAbiV2`, and ABI fuzzer drivers for ABI values and types.
- Existing `solc_ossfuzz`, `strictasm_*`, Yul optimizer fuzzers, and evmone interfaces as implementation patterns.

Add generic fuzzer classes:

| Fuzzer | Input domain | Generic oracle |
|---|---|---|
| `invariant_sol_frontend_fuzzer` | Solidity source units and Standard JSON | Compile result, diagnostics class, AST/type metadata, ABI JSON, storage layout JSON, metadata shape |
| `invariant_sol_runtime_fuzzer` | Solidity contracts plus generated calls/transactions | `soltest`/evmone trace, revert data, logs, state diffs, panic codes |
| `invariant_abi_fuzzer` | ABI types and values | Generic ABI formula checker for standard, packed, event, and error encodings |
| `invariant_import_fuzzer` | Source unit names, import paths, remappings, base/include/allow paths | Import-resolution and host-loader checker derived from registry formulas |
| `invariant_yul_fuzzer` | Yul programs and optimizer settings | Parser/static checker, formal evaluation checker where available, optimizer structural and differential checker |
| `invariant_metadata_layout_fuzzer` | Sources, compiler settings, metadata options, layout options | Metadata/CBOR/layout JSON schema and algebraic suffix/layout checks |

Counterexample handling:

- Minimize source or JSON input using libFuzzer minimization and a structure-aware reducer for protobuf-generated inputs.
- Deduplicate by invariant ID, normalized source/JSON, compiler settings, failing phase, diagnostic class, oracle signature, and coverage hash.
- Store each counterexample with the registry snapshot, compiler version, commit hash, fuzzer seed, minimized input, command line, and reproduction instructions.

## MCP Interface

Implement a local stdio MCP server at `tools/verification/mcp_server.py`. It is a conductor interface only; compilation, solver, and fuzzer work is performed by the C++ backend.

Expose these tools:

| Tool | Parameters | Result |
|---|---|---|
| `list_invariants` | `filter?: {ids?, prefixes?, source_files?, classes?, statuses?, text?}` | Matching invariant summaries with ID, title, class, source file, and current status. |
| `show_invariant` | `id` | Full preserved registry record: ID, title, source file, formal statement, interpretation, preconditions/scope, citations. |
| `show_strategy` | `id` | Classification, symbolic obligation builder, timeout, fuzz fallback, default priority, and current job status. |
| `launch_symbolic_job` | `ids`, `budget?: {timeout_seconds?, priority?}` | Job ID, scheduled invariant IDs, selected builders, and artifact directory. |
| `launch_fuzz_job` | `ids`, `budget?: {seconds?, max_inputs?, priority?}`, `corpus?: string` | Job ID, selected fuzzer classes, corpus path, and artifact directory. |
| `job_status` | `job_id` | State, elapsed time, progress counters, current invariant, latest log excerpt, and artifact availability. |
| `get_job_artifacts` | `job_id`, `kind?: "logs" \| "queries" \| "counterexamples" \| "coverage" \| "reports" \| "all"` | Bounded artifact listing and file contents or paths. |
| `explain_strategy` | `id` | Human-readable explanation of why symbolic, fuzzing, or both were used, including unsupported/inconclusive reasons. |
| `progress_report` | `run_id`, `format?: "json" \| "markdown"` | Aggregate counts by invariant, class, status, strategy, elapsed time, coverage, and findings. |

MCP behavior decisions:

- All tool results include `run_id`, `registry_hash`, `solidity_version`, and `backend_version`.
- Long-running tools return immediately with a `job_id`.
- Logs and artifact retrieval are paginated by byte offset.
- The MCP server never opens network connections and never uses external fuzzing or symbolic frameworks.
- If an AI launches fuzzing for an invariant with no symbolic attempt, the server first schedules the symbolic attempt and marks the fuzz job as dependent on it.

## Efficiency Strategy

Maximize counterexample discovery and confidence per unit time with these fixed decisions:

- Cache compiled artifacts by SHA-256 of normalized Standard JSON input, source contents, compiler settings, optimizer settings, EVM version, metadata settings, model-checker settings, and target output selection.
- Share parsed ASTs, semantic-analysis results, ABI JSON, metadata JSON, storage layout JSON, Yul IR, optimized Yul, bytecode, and generated harness binaries across invariant jobs.
- Run registry validation and classifier coverage before any compiler, solver, or fuzzer job.
- Schedule cheap static obligations first, algebraic SMT second, compiler-output obligations third, BMC/CHC fourth, and fuzzing last unless a previous run already has a fresh inconclusive symbolic result.
- Prioritize fuzzing by: existing symbolic counterexample candidates, unsupported symbolic areas, recently changed compiler subsystems, low input-generation cost, historical coverage gaps, and deduplication novelty.
- Maintain shared seed corpora per class: ABI values, Solidity source units, Yul programs, Standard JSON/import graphs, metadata/layout settings, and runtime call sequences.
- Feed minimized counterexamples back into class corpora only after deduplication and after recording which invariant class they exercise.
- Track edge coverage, compiler phase coverage, oracle coverage, and invariant-class coverage separately.
- Incremental analysis invalidates only artifacts whose cache key includes changed source, settings, or compiler binary hash.

## Generic Tooling Tests

Add only generic tests. Do not add invariant-specific fixtures or expected outputs.

Required generic tests:

- Registry parser loads exactly 202 unique settled invariants from `verification/*.md`.
- Registry parser excludes `verification/ambiguities.md` and rejects `AMB-*` records.
- Registry parser preserves ID, title, source file, formal statement, interpretation, preconditions/scope, and citations.
- Version detector records Solidity `0.8.36` from `CMakeLists.txt`.
- Classifier assigns every registered invariant exactly one primary class, one symbolic strategy, and one fuzz fallback.
- Symbolic scheduler creates an attempt record before fuzz fallback for every invariant.
- Job status transitions are deterministic for queued, running, completed, timed-out, failed, and cancelled jobs.
- Artifact store writes and retrieves logs, SMT queries, coverage summaries, reports, and minimized-input placeholders.
- MCP schemas validate for all listed tools and round-trip representative requests.
- Progress reporter aggregates counts by status, source file, class, and strategy.
- Cache keys change when source, settings, compiler binary hash, EVM version, metadata settings, or model-checker settings change.

## Acceptance Criteria

The implementation is accepted when:

- `tools/verification` builds in the Solidity CMake configuration without requiring external symbolic execution or fuzzing frameworks.
- The registry loader validates exactly 202 settled `INV-*` entries and refuses `verification/ambiguities.md`.
- The generated registry preserves all required fields for every invariant.
- Every invariant in the inventory has a concrete symbolic-first obligation builder and a concrete fuzz fallback class.
- Fuzzing cannot run for an invariant until a symbolic attempt is recorded, except through a command that automatically creates that symbolic attempt first.
- MCP tools can list/filter invariants, show records, show strategies, launch symbolic jobs, launch fuzz jobs, check status, retrieve logs/artifacts/counterexamples/coverage, explain strategy choices, and produce aggregate progress reports.
- Reports distinguish `symbolic_proved`, `symbolic_counterexample`, `symbolic_inconclusive`, `fuzz_counterexample`, `fuzz_no_findings`, and `blocked_by_tooling`.
- Generic tooling tests pass without adding invariant-specific source fixtures, expected outputs, or bespoke tests.

## Assumptions

- The current checkout remains Solidity `0.8.36`; if `CMakeLists.txt` changes, the registry snapshot must record the new version and the run must be treated as a new target.
- In-repo compiler internals, `libsmtutil`, `libsolidity/formal`, `soltest`, and `test/tools/ossfuzz` patterns are the implementation base.
- Configured SMT solvers are used only through existing repo interfaces. If no suitable solver is available, the symbolic attempt is recorded as unsupported and fuzz fallback is scheduled.
- Cryptographic equality, full filesystem behavior, and unbounded heap/string semantics are not forced into SMT when the in-repo model cannot support them; they fall back to generic fuzz/runtime checks.
- External tools may be added later only as optional adapters behind disabled extension points. They are not part of this plan's required implementation.
