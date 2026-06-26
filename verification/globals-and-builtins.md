# Units, Globals, And Built-In Function Invariants

These invariants cover denomination suffixes, cryptographic/math built-ins, and `type(...)` introspection. ABI helper built-ins are merged into `abi.md`.

## Definitions

- Numeric equality in this file is equality of Solidity literal values before assignment to a non-literal type unless otherwise stated.
- `bytes(x)` is the byte representation of `x`.
- `selector(f)` is the ABI function selector of function value `f`.
- `xor` is bitwise exclusive-or over `bytes4`.

### INV-GLOBAL-001 - Ether Denomination Multipliers

- Formal statement: `1 wei = 1`, `1 gwei = 10^9`, and `1 ether = 10^18`; applying an Ether denomination suffix to a literal number multiplies by the corresponding power of ten. A literal number without a postfix is denominated in wei.
- Interpretation: Ether units are compile-time literal multipliers.
- Preconditions/scope: The removed denominations `finney` and `szabo` are not current units.
- Citations: `docs/units-and-global-variables.rst` section "Ether Units", lines 9-24.

### INV-GLOBAL-002 - Time Denomination Multipliers

- Formal statement: `1 seconds = 1`, `1 minutes = 60 seconds`, `1 hours = 60 minutes`, `1 days = 24 hours`, and `1 weeks = 7 days`.
- Interpretation: Time units are naive fixed multipliers over seconds.
- Preconditions/scope: Time suffixes apply to literal numbers, not variables; `years` has been removed.
- Citations: `docs/units-and-global-variables.rst` section "Time Units", lines 28-50.

### INV-GLOBAL-005 - Addmod And Mulmod Precision

- Formal statement: `addmod(x,y,k)` computes `(x+y) mod k` with arbitrary-precision addition and no wrap at `2^256`; `mulmod(x,y,k)` computes `(x*y) mod k` with arbitrary-precision multiplication and no wrap at `2^256`. For Solidity 0.5.0 and later, both assert `k != 0`.
- Interpretation: Modular arithmetic built-ins avoid intermediate 256-bit wraparound.
- Preconditions/scope: The version condition is stated in the docs.
- Citations: `docs/units-and-global-variables.rst` section "Mathematical and Cryptographic Functions", lines 200-208.

### INV-GLOBAL-006 - Hash Built-Ins

- Formal statement: `keccak256(bytes) returns bytes32` computes Keccak-256; `sha256(bytes) returns bytes32` computes SHA-256; `ripemd160(bytes) returns bytes20` computes RIPEMD-160.
- Interpretation: Cryptographic hash built-ins have fixed output types.
- Preconditions/scope: Private-chain precompile availability/gas caveats are operational caveats, not changes to the function signatures.
- Citations: `docs/units-and-global-variables.rst` section "Mathematical and Cryptographic Functions", lines 209-220 and 245-247.

### INV-GLOBAL-007 - Ecrecover Output

- Formal statement: `ecrecover(hash,v,r,s)` returns the address associated with the public key for the ECDSA signature, or the zero address on error; its return type is `address`, not `address payable`.
- Interpretation: Signature recovery has a zero-address failure sentinel.
- Preconditions/scope: The function does not enforce signature uniqueness against malleability.
- Citations: `docs/units-and-global-variables.rst` section "Mathematical and Cryptographic Functions", lines 222-243.

### INV-GLOBAL-008 - ERC-7201 Built-In Formula

- Formal statement: `erc7201(id) = keccak256(keccak256(id) - 1) & ~0xff`.
- Interpretation: The built-in computes the ERC-7201 storage namespace base slot.
- Preconditions/scope: The built-in accepts arbitrary strings, including whitespace, and can be used in compile-time context.
- Citations: `docs/units-and-global-variables.rst` section "Mathematical and Cryptographic Functions", lines 249-253.

### INV-GLOBAL-009 - Contract Type Information

- Formal statement: For contract type `C`, `type(C).name` is the contract name, `type(C).creationCode` is a memory byte array containing creation bytecode, and `type(C).runtimeCode` is a memory byte array containing runtime bytecode.
- Interpretation: `type(C)` exposes compile-time contract metadata as values, with code access guarded against circular bytecode dependencies.
- Preconditions/scope: `creationCode` and `runtimeCode` access is rejected when the emitted bytecode would create a circular bytecode dependency involving the referenced contract. Direct self-access is rejected. Derived-to-base access is allowed when it creates only a one-way dependency from derived bytecode to base bytecode.
- Citations: `docs/units-and-global-variables.rst` section "Type Information", lines 383-414.

### INV-GLOBAL-010 - Interface Identifier

- Formal statement: For interface `I`, `type(I).interfaceId = xor({ selector(f) | f is a function defined within I itself })`, excluding inherited functions.
- Interpretation: Solidity exposes the EIP-165 interface identifier.
- Preconditions/scope: Applies to interface types.
- Citations: `docs/units-and-global-variables.rst` section "Type Information", lines 413-420.

### INV-GLOBAL-011 - Integer Type Bounds Introspection

- Formal statement: For integer type `T`, `type(T).min` is the smallest representable value of `T` and `type(T).max` is the largest representable value of `T`.
- Interpretation: Integer bounds are accessible through `type(T)`.
- Preconditions/scope: Applies to integer types supported by `type(X)`.
- Citations: `docs/types/value-types.rst` section "Integers", lines 48-49; `docs/units-and-global-variables.rst` section "Type Information", lines 421-427.
