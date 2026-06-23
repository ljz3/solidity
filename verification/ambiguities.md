# Ambiguities And Non-Settled Statements

This file records documentation statements that are underspecified, ambiguous, version-dependent, callback/platform-dependent, or otherwise unsuitable as settled invariants.

## AMB-CALL-001 - Solidity Expression Child Evaluation Order

- Citations: `docs/control-structures.rst` section "Order of Evaluation of Expressions", lines 321-328; `docs/types/value-types.rst` section "Booleans", lines 23-31.
- Competing interpretations: One might infer left-to-right expression evaluation from many examples, or infer only that child expressions are evaluated before the parent node.
- Why no precise invariant can be stated: The docs explicitly say the child evaluation order of one expression-tree node is not specified, while separately guaranteeing statement order and Boolean short-circuiting.
- Resolving fact needed: A compiler-version-specific language rule defining child-expression evaluation order, if any.

## AMB-ABI-001 - Packed Encoding With Multiple Dynamic Elements

- Citations: `docs/abi-spec.rst` section "Non-standard Packed Mode", lines 786-800; `docs/units-and-global-variables.rst` section "ABI Encoding and Decoding Functions", lines 142-156.
- Competing interpretations: `abi.encodePacked(a,b)` might be treated as uniquely decodable from the concatenated bytes, or as requiring external length/type boundaries.
- Why no precise invariant can be stated: The docs state packed encoding is ambiguous as soon as there are two dynamically sized elements and that there is no decoding function.
- Resolving fact needed: A schema-level restriction such as "at most one dynamic argument" or externally supplied lengths for all dynamic fields.

## AMB-ABI-002 - Indexed Event Structs With Multiple Dynamic Arrays

- Citations: `docs/abi-spec.rst` section "Encoding of Indexed Event Parameters", lines 806-828; `docs/abi-spec.rst` section "Events", lines 493-505.
- Competing interpretations: The indexed event topic hash might identify a unique struct value, or multiple struct values with different dynamic-array boundaries might hash from the same in-place byte sequence.
- Why no precise invariant can be stated: The docs explicitly say indexed struct encoding is ambiguous if the struct contains more than one dynamically sized array.
- Resolving fact needed: A restriction on indexed struct shapes or an unambiguous length-delimited indexed encoding.

## AMB-SRC-001 - Host Filesystem Loader Platform Dependence

- Citations: `docs/path-resolution.rst` section "Import Callback", lines 50-59; `docs/path-resolution.rst` section "Direct Imports", lines 205-217; `docs/path-resolution.rst` section "Allowed Paths", lines 468-480.
- Competing interpretations: Source unit names that look like paths might be normalized uniformly across platforms, or they might load differently based on path separator, case sensitivity, and symlink behavior.
- Why no precise invariant can be stated: The docs state Host Filesystem Loader lookup is platform-dependent and that VFS source unit names are not normalized like shell paths.
- Resolving fact needed: The exact import callback implementation and host filesystem semantics for the compilation environment.

## AMB-SRC-002 - Future Reservation Of `layout` And `at`

- Citations: `docs/contracts/custom-storage-layout.rst` section "Custom Storage Layout", lines 56-59.
- Competing interpretations: `layout` and `at` can still be ordinary identifiers today, or should be treated as reserved keywords for future compatibility.
- Why no precise invariant can be stated: The docs say the identifiers are not yet reserved but will become reserved in a future breaking release.
- Resolving fact needed: The target compiler version and whether the future breaking release has occurred.

## AMB-LAYOUT-001 - Storage Layout JSON Format Stability

- Citations: `docs/internals/layout_in_storage.rst` section "JSON Output", lines 255-323; `docs/internals/layout_in_storage.rst` section "Layout of State Variables in Storage and Transient Storage", lines 164-170.
- Competing interpretations: The JSON output shape can be treated as stable like storage layout itself, or as an experimental compiler-output schema.
- Why no precise invariant can be stated: The storage layout rules are described as part of the external interface, but the JSON output format is explicitly experimental and subject to non-breaking-release changes.
- Resolving fact needed: A fixed compiler version or a documentation guarantee stabilizing the JSON schema.

## AMB-COMP-001 - ABI Ordering In Metadata

- Citations: `docs/metadata.rst` section "Contract Metadata", lines 181-190; `docs/abi-spec.rst` section "JSON", lines 549-605.
- Competing interpretations: ABI JSON entries could be assumed to appear in declaration order, compiler output order, or an unspecified order.
- Why no precise invariant can be stated: The metadata docs state the ABI definition has no fixed order and can change with compiler versions, even though ABI entry shapes are specified.
- Resolving fact needed: The exact compiler version and its documented ABI ordering policy.

## AMB-COMP-002 - Optimizer Runs Gas/Size Outcome

- Citations: `docs/internals/optimizer.rst` section "Optimizer Parameter Runs", lines 78-91.
- Competing interpretations: Increasing `--optimize-runs` might be treated as a formal monotonic increase in code size and decrease in execution gas, or only as a heuristic trade-off setting.
- Why no precise invariant can be stated: The docs say the parameter specifies "roughly" expected opcode executions and describe a trade-off, but do not state a monotonic theorem for all programs.
- Resolving fact needed: A formal optimizer cost model and proof relating `runs` to code size and execution gas for all inputs.

## AMB-COMP-003 - Optimizer Movability Predicate

- Citations: `docs/internals/optimizer.rst` section "UnusedPruner", lines 995-1002; `docs/internals/optimizer.rst` section "Movability", lines 780-792.
- Competing interpretations: A reader might classify expression statements as removable based on syntactic purity alone, or on the optimizer's dialect-specific movability analysis.
- Why no precise invariant can be stated: The precise movability predicate depends on analysis rules and side-effect modeling beyond the short UnusedPruner statement.
- Resolving fact needed: A complete formal definition of the optimizer's movability predicate for the selected dialect and pipeline.

## AMB-ERROR-001 - Trustworthiness Of Error Data Origin

- Citations: `docs/abi-spec.rst` section "Errors", lines 539-545; `docs/contracts/errors.rst` section "Custom Errors", lines 87-93; `docs/control-structures.rst` section "`try`/`catch`", lines 910-918.
- Competing interpretations: Error data can be interpreted as proof that the direct callee declared and emitted that error, or only as untrusted bytes propagated through calls.
- Why no precise invariant can be stated: The docs warn that error data bubbles through external calls and can be forged by any contract.
- Resolving fact needed: A trusted provenance mechanism for revert data, or a fully known and verified call chain.

## AMB-TRANSIENT-001 - Transient Storage Composability

- Citations: `docs/contracts/transient-storage.rst` section "Transient Storage", lines 98-101; `docs/contracts/transient-storage.rst` section "Composability of Smart Contracts and the Caveats of Transient Storage", lines 111-170.
- Competing interpretations: Multiple calls to a contract can be reasoned about independently as if in separate transactions, or transient values from earlier calls in the same transaction can influence later calls.
- Why no precise invariant can be stated: The docs explicitly describe composability caveats and examples where grouping calls in one transaction changes behavior.
- Resolving fact needed: A contract-specific discipline requiring transient storage to be cleared at call-frame boundaries, or a transaction model that fixes call grouping.

## AMB-EVM-001 - Receive/Fallback Gas Availability

- Citations: `docs/contracts/functions.rst` section "Receive Ether Function", lines 303-315; `docs/contracts/functions.rst` section "Fallback Function", lines 378-391; `docs/types/value-types.rst` section "Members of Addresses", lines 266-276.
- Competing interpretations: A receive or fallback function can rely on exactly 2300 gas for plain transfers, or only on a worst-case 2300-gas stipend under `send`/`transfer`-style calls.
- Why no precise invariant can be stated: The docs use "in the worst case" and also note `send`/`transfer` deprecation and changing opcode costs.
- Resolving fact needed: The exact call mechanism, EVM version, and gas forwarding rule for the transfer.

