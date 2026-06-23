# Selected subsystem and threat model

## Subsystem

The selected subsystem is compiler emission of contract interface metadata:

- ABI JSON from `--standard-json` with `outputSelection` set to `abi` and
  `evm.methodIdentifiers`.
- ABI JSON from `--combined-json abi`.
- Text ABI output from `--abi`.

This covers parser, semantic analysis, ABI type projection, selector derivation,
standard-JSON output routing, and command-line output routing.

## Threat model

The verifier looks for compiler/spec deviations such as:

- Wrong canonical ABI type, for example `uint` instead of `uint256`.
- Wrong mapping for `address payable`, contract types, enums, user-defined value types,
  arrays, and tuples.
- Missing or malformed JSON fields for functions, constructors, receive, fallback,
  events, or errors.
- Incorrect `stateMutability`, `indexed`, or `anonymous` metadata.
- Method identifiers that do not match the Keccak-256 selector required by the ABI spec.
- Inconsistent ABI output between standard JSON and command-line interfaces.
- Incorrect standard-JSON process behavior, especially crashes or non-zero exit for
  valid standard-JSON requests.
- Regressions that only occur for declaration ordering, whitespace, comments, or
  generated small interface variants.

## Non-goals for this first verifier

- It does not execute generated EVM bytecode.
- It does not validate ABI runtime encoding or decoding of values.
- It does not test user-program business logic.
- It does not attempt full grammar fuzzing.
- It does not use symbolic execution because the selected properties are metadata and
  selector invariants with cheaper exact oracles.
