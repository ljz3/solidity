# Mutation-testing plan

## Requirement

Mutation testing must mutate compiler-source or harness-source behavior, not generated
Solidity user programs.

## Implemented mutation validation

`verification/solc_abi_verifier.py mutation` runs intentional harness-source mutants.
Each mutant changes an oracle or interface check and is considered killed only if the
normal smoke corpus fails under that mutant.

Implemented mutants:

- `uint_alias_not_canonical`: the expected ABI model incorrectly leaves `uint` as `uint`.
- `address_payable_not_canonical`: the expected ABI model incorrectly leaves
  `address payable` as `address payable`.
- `wrong_selector_hash`: the selector oracle returns SHA3-256-style selectors instead of
  Keccak-256 selectors.
- `omit_event_indexed`: the expected ABI model drops the event `indexed` field.
- `standard_json_nonzero_required`: the standard-JSON process oracle incorrectly requires
  a non-zero exit code for JSON-reported compilation errors.
- `combined_json_expected_empty`: the combined-JSON differential oracle incorrectly
  expects an empty ABI for non-empty interfaces.

## Compiler-source mutation follow-up

For heavier validation, mutate `libsolidity/interface/ABI.cpp` and rebuild:

- Change `ret["type"] = _encodingType.canonicalName()` for one canonical type case.
- Drop `param["indexed"]` for events.
- Change fallback/receive emitted `type`.

Then run:

```bash
python3 verification/solc_abi_verifier.py run --solc build-verification/solc/solc --mode smoke
```

The default local workflow uses harness-source mutants because they are fast and do not
require repeated C++ rebuilds.
