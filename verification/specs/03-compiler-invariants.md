# Compiler invariants derived from repository specs

## ABI JSON invariants

- `ABI-001`: Every external/public function ABI entry has `type: "function"`, `name`,
  `inputs`, `outputs`, and `stateMutability`.
- `ABI-002`: Function input and output `type` fields use ABI canonical types from
  `docs/abi-spec.rst`.
- `ABI-003`: `uint` and `int` canonicalize to `uint256` and `int256`.
- `ABI-004`: `address payable`, contract types, user-defined value types, and enums map to
  their documented ABI representations.
- `ABI-005`: Structs are represented as `tuple` with `components`; arrays of structs use
  `tuple[]` or `tuple[k]`.
- `ABI-006`: Event entries include `type: "event"`, `name`, `inputs`, `indexed`, and
  `anonymous`.
- `ABI-007`: Error entries include `type: "error"`, `name`, and canonicalized `inputs`.
- `ABI-008`: Constructors, receive functions, and fallback functions use the JSON shape
  documented by the ABI spec: no `name`, no `outputs`, and no inputs for receive/fallback.

## Selector and method identifier invariants

- `SEL-001`: Function selectors are the first four bytes of Keccak-256 over
  `name(canonical_types_without_spaces)`.
- `SEL-002`: Return types are not part of the function selector.
- `SEL-003`: `evm.methodIdentifiers` maps each function signature to its selector.
- `SEL-004`: Interface-only transformations such as comments and whitespace do not change
  ABI entries or method identifiers.

## Compiler interface invariants

- `JSON-001`: `solc --standard-json` reads JSON from stdin and returns JSON on stdout.
- `JSON-002`: For standard-JSON mode, compiler diagnostics are reported in the JSON output.
- `JSON-003`: Standard-JSON mode terminates successfully at the process level for compilation
  errors that are represented in JSON.
- `CLI-001`: `--combined-json abi` and `--standard-json` agree on ABI JSON for the same
  valid source.
- `CLI-002`: `--abi` text output contains the same ABI JSON as standard JSON for the same
  valid source.

## Crash and artifact invariants

- `CRASH-001`: Any signal, timeout, malformed JSON response for a valid standard-JSON request,
  or internal compiler error is a compiler-behavior failure and must write a reproducer.
- `REPRO-001`: Every failure report must include a command and input file path sufficient to
  reproduce the failure.
