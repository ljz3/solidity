# Compiler Metadata And Optimizer Invariants

These invariants cover compiler-generated metadata and only those optimizer properties that the docs state as concrete transformation contracts or conditions.

## Definitions

- `metadata(C)` is the compiler-generated metadata JSON for contract `C`.
- `bytecode(C)` is the runtime bytecode unless creation bytecode is explicitly mentioned.
- `CBOR(x)` is the CBOR encoding of mapping `x`.
- A Yul identifier set is unique when no two visible or introduced identifiers share the same name after the optimizer step.
- `semEq(P,Q)` means programs `P` and `Q` have the same documented semantics under the relevant Yul optimizer assumptions.

### INV-COMP-001 - Metadata Contents

- Formal statement: For each compiled contract, the Solidity compiler automatically generates metadata containing information about interaction (`ABI`, NatSpec) and reproduction/verification (`compiler version`, `compiler settings`, and source files used).
- Interpretation: Metadata is both interface data and build-reproduction data.
- Preconditions/scope: Applies to compiler-generated contract metadata.
- Citations: `docs/metadata.rst` section "Contract Metadata", lines 4-15.

### INV-COMP-002 - Default Metadata Hash Appending

- Formal statement: By default, the compiler appends the IPFS hash of the canonical metadata file and the compiler version to the end of the contract runtime bytecode.
- Interpretation: Metadata affects deployed bytecode by default.
- Preconditions/scope: Other options include Swarm hash or not appending the metadata hash, configured through Standard JSON.
- Citations: `docs/metadata.rst` section "Contract Metadata", lines 16-21; `docs/metadata.rst` section "Encoding of the Metadata Hash in the Bytecode", lines 194-216.

### INV-COMP-003 - Metadata Canonical Formatting

- Formal statement: Properly formatted metadata uses correct quoting, minimized whitespace, alphabetically sorted keys for all objects, and no comments.
- Interpretation: Canonical metadata formatting is deterministic over key order and whitespace.
- Preconditions/scope: The example in the docs contains comments only for explanation.
- Citations: `docs/metadata.rst` section "Contract Metadata", lines 32-36.

### INV-COMP-004 - Metadata Change Bytecode Sensitivity

- Formal statement: Because bytecode contains a metadata hash by default, any metadata change may change bytecode; this includes filename/path changes and any source whitespace change because metadata contains hashes of all used sources.
- Interpretation: Reproducible bytecode depends on metadata stability.
- Preconditions/scope: Applies when metadata hash appending is enabled.
- Citations: `docs/metadata.rst` section "Contract Metadata", lines 181-185.

### INV-COMP-005 - CBOR Metadata Length Trailer

- Formal statement: Metadata retrieval information is stored CBOR-encoded at the end of bytecode, and the last two bytes of the bytecode indicate the length of that CBOR-encoded information.
- Interpretation: The bytecode suffix is self-delimiting by its final two-byte length.
- Preconditions/scope: The CBOR mapping may contain keys beyond those listed in the example.
- Citations: `docs/metadata.rst` section "Encoding of the Metadata Hash in the Bytecode", lines 218-235.

### INV-COMP-006 - No-CBOR Metadata Option

- Formal statement: Passing `--no-cbor-metadata` or setting Standard JSON `settings.metadata.appendCBOR` to `false` skips appending CBOR metadata to deployed bytecode.
- Interpretation: Metadata hash embedding can be disabled.
- Preconditions/scope: Applies to deployed bytecode metadata appending.
- Citations: `docs/metadata.rst` section "Encoding of the Metadata Hash in the Bytecode", lines 230-232.

### INV-COMP-007 - Optimizer Runs Parameter Bound

- Formal statement: The optimizer runs parameter has maximum value `2^32 - 1`, and it is not the number of optimizer iterations.
- Interpretation: `--optimize-runs` is a trade-off parameter, not an iteration count.
- Preconditions/scope: The docs describe the semantic meaning only roughly; gas-size trade-off claims are listed in `ambiguities.md`.
- Citations: `docs/internals/optimizer.rst` section "Optimizer Parameter Runs", lines 78-91.

### INV-COMP-008 - Disambiguator Uniqueness

- Formal statement: The Disambiguator returns a fresh AST copy in which all identifiers have unique names; all subsequent optimizer stages preserve uniqueness by generating fresh unique names for any new identifier.
- Interpretation: Later optimizer passes can ignore lexical scope for identifier lookup.
- Preconditions/scope: Applies to the documented Yul optimizer pipeline after Disambiguator.
- Citations: `docs/internals/optimizer.rst` section "Disambiguator", lines 390-400.

### INV-COMP-009 - FunctionHoister Semantic Equivalence

- Formal statement: After Disambiguator, FunctionHoister transforms a Yul AST by moving all function definitions to the end of the topmost block, and the transformation is semantically equivalent.
- Interpretation: Hoisting functions after name disambiguation preserves behavior.
- Preconditions/scope: The semantic equivalence claim is scoped to running after Disambiguator.
- Citations: `docs/internals/optimizer.rst` section "FunctionHoister", lines 403-412.

### INV-COMP-010 - FunctionGrouper Normal Form

- Formal statement: After Disambiguator and FunctionHoister, FunctionGrouper produces a root block of form `{ I F... }`, where `I` is a possibly empty block containing no function definitions, and `F...` is a list of function definitions such that no function contains a function definition.
- Interpretation: FunctionGrouper separates non-function top-level statements from function definitions.
- Preconditions/scope: FunctionGrouper must be applied after Disambiguator and FunctionHoister.
- Citations: `docs/internals/optimizer.rst` section "FunctionGrouper", lines 416-432.

### INV-COMP-011 - DeadCodeEliminator Removal Scope

- Formal statement: DeadCodeEliminator removes unreachable code, where unreachable code is code within a block preceded by `leave`, `return`, `invalid`, `break`, `continue`, `selfdestruct`, `revert`, or a call to a user-defined function that recurses infinitely. Function definitions are retained.
- Interpretation: The pass removes unreachable statements but keeps function definitions conservatively.
- Preconditions/scope: Requires ForLoopInitRewriter, FunctionHoister, and FunctionGrouper.
- Citations: `docs/internals/optimizer.rst` section "DeadCodeEliminator", lines 957-972.

### INV-COMP-012 - EqualStoreEliminator Condition

- Formal statement: EqualStoreEliminator removes an `mstore(k,v)` or `sstore(k,v)` call if a previous identical store to `k` with value `v` exists, no other store occurs in between, and neither `k` nor `v` changes.
- Interpretation: Redundant equal stores can be eliminated under unchanged key/value conditions.
- Preconditions/scope: The pass is effective after SSA and CommonSubexpressionEliminator; prerequisites include Disambiguator and ForLoopInitRewriter.
- Citations: `docs/internals/optimizer.rst` section "EqualStoreEliminator", lines 976-989.

### INV-COMP-013 - UnusedPruner Removal Scope

- Formal statement: UnusedPruner removes definitions of never-referenced functions, declarations of never-referenced variables, and movable expression statements not assigned to anything; if a never-referenced declaration assigns a non-movable expression, the expression is retained but its value is discarded.
- Interpretation: The pass prunes unused bindings while preserving necessary side effects.
- Preconditions/scope: Depends on the optimizer's movability classification.
- Citations: `docs/internals/optimizer.rst` section "UnusedPruner", lines 990-1002.
