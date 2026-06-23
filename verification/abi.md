# ABI Invariants

These invariants are extracted only from `docs/abi-spec.rst` and related ABI references in `docs/units-and-global-variables.rst`.

## Definitions

- `B` is the set of finite byte strings. `len(x)` is the number of bytes in `x`.
- `x || y` is byte-string concatenation.
- `keccak(x)` is Keccak-256 applied to byte string `x`; `first4(x)` is the first four bytes of `x`.
- `canonical(T)` is the canonical ABI type string for ABI type `T`, as used in selectors and ABI JSON.
- For a callable or error name `n` with ABI parameter types `T1,...,Tk`, `sig(n,T1,...,Tk) = n + "(" + join(",", canonical(T1),...,canonical(Tk)) + ")"`, with no spaces.
- `selector(n,T1,...,Tk) = first4(keccak(sig(n,T1,...,Tk)))`.
- `enc_T(v)` is the ABI encoding of value `v` at ABI type `T`; when `T` is clear, write `enc(v)`.
- `enc_uint256(n)` is `enc_T(n)` for `T = uint256`.
- `types(A)` is the ordered sequence of ABI types of an ordered parameter sequence `A`.
- `padR32(x)` appends the minimum number of zero bytes to make `len(x)` a multiple of 32. `padL32(x,b)` prepends byte `b` until the result is 32 bytes.
- `utf8(s)` is the UTF-8 byte sequence for string `s`.
- `Dyn(T)` means ABI type `T` is dynamic; `Static(T)` means `not Dyn(T)`.
- `Topic_i` is the `i`-th EVM log topic, zero-indexed.
- For an event declaration, `EVENT_ARGS` is its full ordered parameter sequence, `EVENT_INDEXED_ARGS` is its ordered indexed subsequence, and `EVENT_NON_INDEXED_ARGS` is its ordered non-indexed subsequence.

### INV-ABI-001 - Function Selector Derivation

- Formal statement: For any ABI function `f` with parameter ABI types `T1,...,Tn`, the first four bytes of calldata for a call to `f` are `selector(f,T1,...,Tn)`. Return types and data location specifiers are not arguments of `sig`.
- Interpretation: ABI dispatch is determined only by the function name and canonical parameter types.
- Preconditions/scope: Applies to contract ABI function calls with strongly typed, compile-time-known static interfaces; library ABIs have documented differences.
- Citations: `docs/abi-spec.rst` section "Basic Design", lines 16-19; `docs/abi-spec.rst` section "Function Selector", lines 24-37.

### INV-ABI-002 - Function Call Payload

- Formal statement: For a call `f(a1,...,an)` with ABI parameter tuple type `(T1,...,Tn)`, `calldata = selector(f,T1,...,Tn) || enc_(T1,...,Tn)(a1,...,an)`.
- Interpretation: Encoded arguments begin at byte offset 4 of calldata.
- Preconditions/scope: Applies to standard contract ABI calls, not to non-standard packed mode or the different library calling convention.
- Citations: `docs/abi-spec.rst` section "Argument Encoding", lines 40-45; `docs/abi-spec.rst` section "Function Selector and Argument Encoding", lines 226-232.

### INV-ABI-003 - Return Tuple Encoding

- Formal statement: If function `f` returns values `v1,...,vk` with ABI return tuple type `(R1,...,Rk)`, then `returndata = enc_(R1,...,Rk)(v1,...,vk)`.
- Interpretation: ABI return data has no leading function selector.
- Preconditions/scope: Applies to normal ABI return values.
- Citations: `docs/abi-spec.rst` section "Argument Encoding", lines 43-45; `docs/abi-spec.rst` section "Function Selector and Argument Encoding", lines 233-237.

### INV-ABI-004 - Dynamic Type Classification

- Formal statement: `Dyn(T)` iff `T` is `bytes`, `string`, `U[]` for any `U`, `U[k]` where `Dyn(U)` and `k >= 0`, or `(T1,...,Tk)` where `exists i in [1,k]. Dyn(Ti)`. All other ABI types are static.
- Interpretation: Dynamic-ness is structural and propagates through arrays and tuples.
- Preconditions/scope: Applies to ABI types in the formal encoding specification.
- Citations: `docs/abi-spec.rst` section "Formal Specification of the Encoding", lines 142-156.

### INV-ABI-005 - Tuple Head-Tail Encoding

- Formal statement: For tuple value `X=(X1,...,Xk)` of type `(T1,...,Tk)`, `enc(X)=head(X1)||...||head(Xk)||tail(X1)||...||tail(Xk)`, where if `Static(Ti)` then `head(Xi)=enc_Ti(Xi)` and `tail(Xi)=""`; if `Dyn(Ti)` then `head(Xi)=enc_uint256(len(head(X1)||...||head(Xk)||tail(X1)||...||tail(Xi-1)))` and `tail(Xi)=enc_Ti(Xi)`.
- Interpretation: Dynamic tuple components are represented in the head by offsets to their tail data.
- Preconditions/scope: The offset is relative to the start of `enc(X)`.
- Citations: `docs/abi-spec.rst` section "Formal Specification of the Encoding", lines 164-185.

### INV-ABI-006 - Fixed Array Encoding

- Formal statement: For fixed array `X:T[k]`, `enc_T[k](X)=enc_(T,...,T)(X[0],...,X[k-1])`.
- Interpretation: ABI fixed arrays are encoded exactly as same-length tuples of their elements.
- Preconditions/scope: ABI permits zero-length fixed arrays, but the Solidity compiler does not support them.
- Citations: `docs/abi-spec.rst` section "Types", lines 78-85; `docs/abi-spec.rst` section "Formal Specification of the Encoding", lines 187-192.

### INV-ABI-007 - Dynamic Array Encoding

- Formal statement: For dynamic array `X:T[]` with `k` elements, `enc_T[](X)=enc_uint256(k)||enc_(T[k])(X[0],...,X[k-1])`.
- Interpretation: Dynamic arrays encode their element count before the element data.
- Preconditions/scope: `k` is treated as `uint256`.
- Citations: `docs/abi-spec.rst` section "Formal Specification of the Encoding", lines 194-199.

### INV-ABI-008 - Bytes Encoding

- Formal statement: For `X:bytes` with `len(X)=k`, `enc_bytes(X)=enc_uint256(k)||padR32(X)`.
- Interpretation: ABI dynamic bytes encode the byte length, then the bytes, then right zero padding.
- Preconditions/scope: Padding is the minimum needed so the full encoding length is a multiple of 32.
- Citations: `docs/abi-spec.rst` section "Formal Specification of the Encoding", lines 201-205.

### INV-ABI-009 - String Encoding Uses UTF-8 Byte Length

- Formal statement: For `X:string`, `enc_string(X)=enc_bytes(utf8(X))`, and the length encoded is `len(utf8(X))`, not a character count.
- Interpretation: ABI strings are dynamic byte arrays over UTF-8.
- Preconditions/scope: Applies to ABI `string`.
- Citations: `docs/abi-spec.rst` section "Types", lines 86-90; `docs/abi-spec.rst` section "Formal Specification of the Encoding", lines 207-211.

### INV-ABI-010 - Primitive Word Encoding

- Formal statement: For `uint<M>`, `enc` is the big-endian unsigned value left-padded with zero bytes to 32 bytes. For `int<M>`, `enc` is the big-endian two's-complement value left-padded with `0xff` if negative and `0x00` otherwise to 32 bytes. For `address`, `enc` is as `uint160`. For `bool`, `false` encodes as `uint8(0)` and `true` as `uint8(1)`.
- Interpretation: ABI primitive scalar encodings occupy one 32-byte word.
- Preconditions/scope: `0 < M <= 256` and `M % 8 = 0` for ABI integer types.
- Citations: `docs/abi-spec.rst` section "Types", lines 52-76; `docs/abi-spec.rst` section "Formal Specification of the Encoding", lines 213-218.

### INV-ABI-011 - Fixed Bytes Encoding

- Formal statement: For `X:bytes<M>`, `enc(X)=X||0x00^(32-M)` with `0 < M <= 32`.
- Interpretation: Fixed-size byte arrays are right-padded, unlike integers.
- Preconditions/scope: Applies to ABI `bytes<M>`.
- Citations: `docs/abi-spec.rst` section "Types", lines 74-76; `docs/abi-spec.rst` section "Formal Specification of the Encoding", lines 222-224.

### INV-ABI-012 - Encodings Are Word-Multiple Length

- Formal statement: For every ABI value `X`, `len(enc(X)) mod 32 = 0`.
- Interpretation: Standard ABI encodings are aligned to 32-byte words.
- Preconditions/scope: Applies to the formal ABI encoding, not packed mode.
- Citations: `docs/abi-spec.rst` section "Formal Specification of the Encoding", lines 158-162 and 224.

### INV-ABI-013 - Solidity-to-ABI Type Projection

- Formal statement: `ABI(address payable)=address`, `ABI(contract C)=address`, `ABI(enum E)=uint8`, `ABI(UDVT C is V)=ABI(V)`, and `ABI(struct S)=tuple`.
- Interpretation: Several Solidity-only types are represented by existing ABI types.
- Preconditions/scope: For enums, this states the current ABI mapping documented for Solidity 0.8.x and later; older enum behavior is version-dependent.
- Citations: `docs/abi-spec.rst` section "Mapping Solidity to ABI types", lines 100-126.

### INV-ABI-014 - Event Topic Layout

- Formal statement: For event `E` with non-indexed argument sequence `N` and indexed sequence `I`: if `E` is not anonymous, `Topic_0=keccak(sig(E,types(EVENT_ARGS)))` and indexed arguments occupy topics starting at `Topic_1`; if `E` is anonymous, indexed arguments occupy topics starting at `Topic_0`. `data=enc(tuple(N))`.
- Interpretation: Non-anonymous events reserve the first topic for the event signature hash.
- Preconditions/scope: Indexed argument count is at most 3 for non-anonymous events and at most 4 for anonymous events.
- Citations: `docs/abi-spec.rst` section "Events", lines 470-491; `docs/contracts/events.rst` section "Events", lines 26-34 and 62-67.

### INV-ABI-015 - Indexed Event Argument Encoding

- Formal statement: For indexed event argument `x`: if its ABI encoding length is at most 32 bytes and it is not a complex or dynamic type, its topic stores the value directly, padded or sign-extended to 32 bytes; if it is dynamic or complex, including arrays, `string`, `bytes`, or structs, its topic stores `keccak(indexedEnc(x))`.
- Interpretation: Indexed dynamic values are searchable by hash but not directly decodable from the topic.
- Preconditions/scope: `indexedEnc` is the special in-place encoding defined for indexed event parameters.
- Citations: `docs/abi-spec.rst` section "Events", lines 493-505; `docs/abi-spec.rst` section "Encoding of Indexed Event Parameters", lines 806-823.

### INV-ABI-016 - Error Return Data Encoding

- Formal statement: For custom error instance `E(a1,...,an)` with parameter types `T1,...,Tn`, `revertdata = selector(E,T1,...,Tn)||enc_(T1,...,Tn)(a1,...,an)`.
- Interpretation: Custom errors use the same wire format as a function call to a function with the error's name and parameter types.
- Preconditions/scope: Error selectors `0x00000000` and `0xffffffff` are reserved and should not be used for declared custom errors.
- Citations: `docs/abi-spec.rst` section "Errors", lines 510-537; `docs/contracts/errors.rst` section "Custom Errors", lines 68-72.

### INV-ABI-017 - ABI JSON Function Shape

- Formal statement: A contract ABI JSON value is an array of descriptions. A function-like description has `type in {"function","constructor","receive","fallback"}` and `stateMutability in {"pure","view","nonpayable","payable"}`. Constructor, receive, and fallback descriptions have no `name` and no `outputs`; receive and fallback descriptions also have no `inputs`.
- Interpretation: The ABI JSON schema distinguishes normal functions from special functions by fields.
- Preconditions/scope: Applies to the ABI JSON description format.
- Citations: `docs/abi-spec.rst` section "JSON", lines 549-576.

### INV-ABI-018 - ABI JSON Event And Error Shape

- Formal statement: An event description has `type="event"`, `name`, `inputs`, and `anonymous`; each event input has `name`, `type`, optional `components`, and `indexed`. An error description has `type="error"`, `name`, and `inputs`; each error input has `name`, `type`, and optional `components`.
- Interpretation: Events and errors have distinct ABI JSON schemas.
- Preconditions/scope: ABI JSON may contain multiple errors with identical names or signatures; ABI identity for errors ignores declaration location.
- Citations: `docs/abi-spec.rst` section "JSON", lines 577-605.

### INV-ABI-019 - Tuple Components In ABI JSON

- Formal statement: For a typed variable whose canonical ABI type reaches a tuple, the JSON `type` value is `"tuple"` followed by any array suffixes, and the tuple fields are represented in `components`; `indexed` is not allowed inside `components`.
- Interpretation: Tuple structure is represented recursively in ABI JSON.
- Preconditions/scope: Applies to ABI JSON typed-variable objects.
- Citations: `docs/abi-spec.rst` section "Handling tuple types", lines 648-660.

### INV-ABI-020 - Strict Encoding Mode

- Formal statement: ABI strict mode is exactly the formal `enc` encoding with offsets chosen as small as possible subject to non-overlap of data areas; therefore gaps are forbidden. Solidity's ABI encoder always emits strict-mode data.
- Interpretation: Solidity-produced ABI data has canonical minimal offsets.
- Preconditions/scope: Solidity's ABI decoder currently does not enforce strict mode.
- Citations: `docs/abi-spec.rst` section "Strict Encoding Mode", lines 739-748.

### INV-ABI-021 - Packed Mode Encoding Rules

- Formal statement: In `abi.encodePacked`, all direct arguments are encoded in-place; direct arguments shorter than 32 bytes are not padded or sign-extended unless they are arrays, `string`, or `bytes`; dynamic types are encoded without length; array encoding is the concatenation of padded element encodings; nested arrays and structs are unsupported.
- Interpretation: Packed mode is not the standard ABI head-tail encoding.
- Preconditions/scope: Applies only to Solidity's non-standard packed mode.
- Citations: `docs/abi-spec.rst` section "Non-standard Packed Mode", lines 750-784.

### INV-ABI-022 - ABI Helper Equivalences

- Formal statement: `abi.encode(xs) = enc(tuple(xs))`; `abi.encodeWithSelector(s,xs) = s || enc(tuple(xs))`; `abi.encodeWithSignature(sig,xs) = abi.encodeWithSelector(bytes4(keccak256(bytes(sig))), xs)`; `abi.encodeCall(fp,xs) = abi.encodeWithSelector(fp.selector,xs)` after full type checking against `fp`.
- Interpretation: The global ABI helper functions are defined in terms of standard ABI encoding and selectors.
- Preconditions/scope: Packed helper behavior is governed by INV-ABI-021, not this invariant.
- Citations: `docs/units-and-global-variables.rst` section "ABI Encoding and Decoding Functions", lines 139-156; `docs/abi-spec.rst` section "Function Selector and Argument Encoding", lines 226-237.

### INV-ABI-023 - Non-Anonymous Event Selector Member

- Formal statement: For a non-anonymous event `E`, `E.selector` is a `bytes32` value equal to `keccak(sig(E,types(EVENT_ARGS)))`, the same value used as the default event topic.
- Interpretation: Solidity exposes the non-anonymous event signature hash as `event.selector`.
- Preconditions/scope: Anonymous events do not have this selector member behavior.
- Citations: `docs/contracts/events.rst` section "Members of Events", lines 79-83; `docs/contracts/events.rst` section "Events", lines 62-67.
