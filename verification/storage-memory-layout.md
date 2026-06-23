# Storage, Transient Storage, Memory, And Calldata Layout Invariants

These invariants cover persistent storage, transient storage, dynamic storage data, memory layout, and calldata layout.

## Definitions

- A storage slot is a 32-byte word indexed by `uint256`.
- `slot(x)` is the base slot assigned to state variable or data object `x`.
- `offset(x)` is the byte offset of `x` within its slot, counted from the lower-order end where applicable.
- `keccak256(w)` is Keccak-256 over the 32-byte ABI-style representation of word `w` unless concatenation is explicitly stated.
- `h(k)` is the mapping-key encoding function documented for storage mapping lookup.
- `concat(a,b)` is byte-string concatenation.
- `layoutBase(C)` is the custom storage base slot for contract `C`, or `0` if none is specified.

### INV-LAYOUT-001 - Storage And Transient Independence

- Formal statement: Persistent storage and transient storage layouts are completely independent; storage and transient state variables do not affect each other's assigned locations.
- Interpretation: Interleaving storage and transient declarations has no cross-layout side effect.
- Preconditions/scope: Current docs support only value types for transient storage.
- Citations: `docs/internals/layout_in_storage.rst` section "Layout of State Variables in Storage and Transient Storage", lines 4-13; `docs/contracts/transient-storage.rst` section "Transient Storage", lines 28-43.

### INV-LAYOUT-002 - In-Place Storage Ordering

- Formal statement: Except for mappings and dynamically sized arrays, state variables are stored contiguously item after item starting at slot `layoutBase(C)`, with the first state variable in the first slot. Each variable has a byte size determined by type.
- Interpretation: Static storage layout is declaration-order-based, shifted by a custom base when present.
- Preconditions/scope: Inheritance and packing rules refine this base rule.
- Citations: `docs/internals/layout_in_storage.rst` section "Layout of State Variables in Storage and Transient Storage", lines 15-23; `docs/contracts/custom-storage-layout.rst` section "Custom Storage Layout", lines 9-12.

### INV-LAYOUT-003 - Storage Packing Rules

- Formal statement: The first item in a storage slot is lower-order aligned; value types use only necessary bytes; a value type that does not fit in the remaining slot bytes starts the next slot; structs and array data always start a new slot and pack their items tightly; items after struct or array data always start a new slot.
- Interpretation: Packing is greedy for value types but arrays and structs impose slot boundaries.
- Preconditions/scope: Applies to storage and transient storage layout rules where the type is supported.
- Citations: `docs/internals/layout_in_storage.rst` section "Layout of State Variables in Storage and Transient Storage", lines 21-29.

### INV-LAYOUT-004 - Inheritance Storage Order

- Formal statement: For a contract with inheritance, state-variable order is determined by the C3-linearized order of contracts starting with the most base-ward contract. If packing permits, variables from different contracts may share a storage slot.
- Interpretation: Base and derived variables participate in one packed layout.
- Preconditions/scope: Applies to storage layout in valid inheritance hierarchies.
- Citations: `docs/internals/layout_in_storage.rst` section "Layout of State Variables in Storage and Transient Storage", lines 30-35.

### INV-LAYOUT-005 - Custom Storage Layout Shift

- Formal statement: A topmost contract with `layout at b` shifts all static storage variable slots in its inheritance tree by `b` while preserving relative positions; dynamic array and mapping locations are indirectly affected through their shifted base slots.
- Interpretation: Custom layout changes the base slot, not the relative order.
- Preconditions/scope: `layout at` is allowed only on the topmost contract, not on abstract contracts, interfaces, or libraries, and it does not affect transient state variables.
- Citations: `docs/contracts/custom-storage-layout.rst` section "Custom Storage Layout", lines 22-53; `docs/internals/layout_in_storage.rst` section "Layout of State Variables in Storage and Transient Storage", lines 37-47.

### INV-LAYOUT-006 - Custom Layout Base Expression

- Formal statement: `layout at e` is valid only if `e` is an integer literal expression evaluable at compile time yielding a `uint256` value; constants initialized by such expressions and `erc7201` are also allowed. If the selected base slot would push static variables past the end of storage, compilation errors.
- Interpretation: Custom layout bases are compile-time `uint256` constants with no static wraparound.
- Preconditions/scope: Dynamic mapping and array data areas are excluded from the static wraparound check.
- Citations: `docs/contracts/custom-storage-layout.rst` section "Custom Storage Layout", lines 25-37.

### INV-LAYOUT-007 - Dynamic Array Base Slot

- Formal statement: A dynamic array assigned base slot `p` occupies slot `p` for its length, except `bytes` and `string`; its element data starts at slot `keccak256(p)` and is laid out like a statically sized array.
- Interpretation: Dynamic arrays separate length from data area.
- Preconditions/scope: Element packing follows normal array storage layout; dynamic arrays of dynamic arrays apply recursively.
- Citations: `docs/internals/layout_in_storage.rst` section "Mappings and Dynamic Arrays", lines 173-199.

### INV-LAYOUT-008 - Mapping Base Slot And Key Location

- Formal statement: A mapping assigned base slot `p` leaves `p` empty for uniqueness. For key `k`, the value data starts at `keccak256(concat(h(k), p))`; for value types, `h(k)` pads the key as for memory storage, and for strings/byte arrays, `h(k)` is unpadded data.
- Interpretation: Mapping lookup is hash-based and separated by the mapping's base slot.
- Preconditions/scope: If the mapping value is non-value type, the computed slot is the start of that value's data and member offsets may be added.
- Citations: `docs/internals/layout_in_storage.rst` section "Mappings and Dynamic Arrays", lines 184-209.

### INV-LAYOUT-009 - Nested Dynamic Array Element Formula

- Formal statement: For `x:uint24[][]` stored at slot `p`, the slot containing `x[i][j]` is `keccak256(keccak256(p) + i) + floor(j / floor(256 / 24))`, and the value is `(v >> ((j mod floor(256 / 24)) * 24)) & type(uint24).max` from that slot word `v`.
- Interpretation: Nested dynamic arrays recursively hash base locations and pack small elements.
- Preconditions/scope: This formula is documented specifically for `uint24[][]`.
- Citations: `docs/internals/layout_in_storage.rst` section "Mappings and Dynamic Arrays", lines 192-199.

### INV-LAYOUT-010 - Bytes And String Short Encoding

- Formal statement: For storage `bytes` or `string` value of length `l <= 31`, the data bytes are stored left-aligned in the higher-order bytes of slot `p`, and the lowest-order byte stores `2*l`; the lowest bit is zero.
- Interpretation: Short byte arrays and strings are inlined into their base slot.
- Preconditions/scope: `bytes` and `string` use identical storage encoding.
- Citations: `docs/internals/layout_in_storage.rst` section "`bytes` and `string`", lines 237-249.

### INV-LAYOUT-011 - Bytes And String Long Encoding

- Formal statement: For storage `bytes` or `string` value of length `l >= 32`, slot `p` stores `2*l + 1`, the lowest bit is one, and data bytes are stored starting at `keccak256(p)`.
- Interpretation: Long byte arrays and strings use hashed out-of-slot data areas.
- Preconditions/scope: Invalidly encoded slots may cause `Panic(0x22)` when compiling via IR.
- Citations: `docs/internals/layout_in_storage.rst` section "`bytes` and `string`", lines 240-253.

### INV-LAYOUT-012 - Storage Layout Is External Interface

- Formal statement: Solidity treats storage variable layout rules as part of the external interface of the language because storage pointers can be passed to libraries; any change to these rules is a breaking language change.
- Interpretation: Storage layout rules are intended to be stable across non-breaking releases.
- Preconditions/scope: This does not make the experimental JSON layout output format stable.
- Citations: `docs/internals/layout_in_storage.rst` section "Layout of State Variables in Storage and Transient Storage", lines 164-170; `docs/internals/layout_in_storage.rst` section "JSON Output", lines 321-323.

### INV-LAYOUT-013 - Storage Layout JSON Top-Level Shape

- Formal statement: Requested storage or transient storage layout output is a JSON object with keys `storage` and `types`; each `storage` array element contains `astId`, `contract`, `label`, `offset`, `slot`, and `type`, where `slot` is represented as a string.
- Interpretation: The compiler exposes layout metadata through Standard JSON.
- Preconditions/scope: The JSON output format is experimental and subject to change in non-breaking releases; this invariant is current-format scoped.
- Citations: `docs/internals/layout_in_storage.rst` section "JSON Output", lines 255-323.

### INV-LAYOUT-014 - Memory Reserved Regions

- Formal statement: Solidity reserves memory byte ranges `0x00..0x3f` for scratch space, `0x40..0x5f` for the free memory pointer, and `0x60..0x7f` for the zero slot. The free memory pointer initially points to `0x80`; the zero slot should never be written.
- Interpretation: Solidity memory starts with fixed reserved regions.
- Preconditions/scope: Scratch space may be used between statements by inline assembly.
- Citations: `docs/internals/layout_in_memory.rst` section "Layout in Memory", lines 5-17.

### INV-LAYOUT-015 - Memory Allocation Monotonicity

- Formal statement: Solidity places each new memory object at the free memory pointer and never frees memory.
- Interpretation: Memory allocation is monotonic in current Solidity behavior.
- Preconditions/scope: Some temporary areas larger than scratch space may be placed at the free memory pointer without updating the pointer and may or may not be zeroed.
- Citations: `docs/internals/layout_in_memory.rst` section "Layout in Memory", lines 18-37.

### INV-LAYOUT-016 - Memory Array Layout

- Formal statement: Elements of Solidity memory arrays occupy multiples of 32 bytes, including `bytes1[]` but excluding `bytes` and `string`. A dynamic memory array stores its length in the first slot followed by its elements. Multi-dimensional memory arrays are pointers to memory arrays.
- Interpretation: Memory arrays do not use storage-style tight packing except for `bytes` and `string`.
- Preconditions/scope: Applies to Solidity memory layout.
- Citations: `docs/internals/layout_in_memory.rst` section "Layout in Memory", lines 21-25; `docs/internals/layout_in_memory.rst` section "Differences to Layout in Storage", lines 40-72.

### INV-LAYOUT-017 - Calldata ABI Layout

- Formal statement: Function-call input data is assumed to use ABI format, including argument padding to multiples of 32 bytes. Internal function calls use a different convention.
- Interpretation: External calldata follows the ABI, not Solidity's internal call layout.
- Preconditions/scope: Applies to function-call input data.
- Citations: `docs/internals/layout_in_calldata.rst` section "Layout of Call Data", lines 5-10.

### INV-LAYOUT-018 - Constructor Argument Placement

- Formal statement: Constructor arguments are ABI-encoded and appended directly to the end of the contract code; the constructor accesses them through a hard-coded offset rather than `codesize`.
- Interpretation: Constructor calldata is embedded after creation code for access at deployment.
- Preconditions/scope: Applies to constructor arguments of a contract.
- Citations: `docs/internals/layout_in_calldata.rst` section "Layout of Call Data", lines 12-15.

### INV-LAYOUT-019 - Transient Storage Lifetime

- Formal statement: Transient storage is scoped to the current transaction; after the transaction ends, transient storage is reset to zero.
- Interpretation: Transient storage is not persistent state.
- Preconditions/scope: EVM version `cancun` or newer is required.
- Citations: `docs/contracts/transient-storage.rst` section "Transient Storage", lines 9-18.

### INV-LAYOUT-020 - Transient Variable Declaration Restrictions

- Formal statement: A transient storage variable cannot be initialized in place, cannot be `constant` or `immutable`, must currently be a value-type state variable, and receives its type default value.
- Interpretation: Transient variables are state variables with restricted declaration forms.
- Preconditions/scope: Reference-type, local, and parameter transient variables are not currently supported.
- Citations: `docs/contracts/transient-storage.rst` section "Transient Storage", lines 20-43.

### INV-LAYOUT-021 - Transient Storage Ownership

- Formal statement: Transient storage is private to its owning contract. Under `DELEGATECALL` or `CALLCODE`, the owner is the caller that issued the instruction; under `CALL` or `STATICCALL`, the owner is the callee target.
- Interpretation: Transient storage follows persistent-storage ownership rules across call modes.
- Preconditions/scope: Only owning contract frames may access their transient store, and all such frames share the same store.
- Citations: `docs/contracts/transient-storage.rst` section "Transient Storage", lines 76-91.

### INV-LAYOUT-022 - Transient Storage Mutability And Revert

- Formal statement: Reading transient storage is not `pure`; writing transient storage is not `view`. `TSTORE` in `STATICCALL` raises an exception, while `TLOAD` is allowed. If a frame reverts, all transient writes performed from frame entry to return, including inner-call writes, are reverted.
- Interpretation: Transient storage participates in mutability checks and call-frame reversion.
- Preconditions/scope: Applies to transient storage operations.
- Citations: `docs/contracts/transient-storage.rst` section "Transient Storage", lines 79-101.

