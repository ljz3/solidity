# Type And Value Invariants

These invariants cover Solidity value types, reference types, operators, conversions, mappings, arrays, literals, and default values.

## Definitions

- `type(e)` is the static type of expression `e`.
- `Range(T)` is the set of runtime values representable by type `T`.
- `Implicit(A,B)` means values of type `A` are implicitly convertible to type `B`.
- `Explicit(A,B)` means Solidity permits an explicit conversion from `A` to `B`.
- `default(T)` is the initial/default value of type `T`.
- `DL(e) in {storage,memory,calldata}` is the data location of a reference-typed expression.
- `Panic(c)` is the built-in panic error with code `c`.
- `byteLen(x)` is the byte length of a byte sequence or string representation.
- `Members(C)` is the set of Solidity members of contract type `C`.
- `Integer` is the union of all Solidity signed and unsigned integer types.
- `mobile(l)` is the smallest integer type that can hold number literal value `l`; unsigned types of the same bit width are considered smaller than signed types.

### INV-TYPE-001 - Boolean Domain

- Formal statement: `Range(bool) = {false, true}`.
- Interpretation: No other Boolean runtime values exist at the Solidity language level.
- Preconditions/scope: Applies to Solidity `bool`.
- Citations: `docs/types/value-types.rst` section "Booleans", lines 18-31.

### INV-TYPE-002 - Integer Type Families And Aliases

- Formal statement: For unsigned integers, valid bit widths are `M in {8,16,...,256}` and `Range(uintM)=[0,2^M-1]`. For signed integers, valid bit widths are `M in {8,16,...,256}` and `Range(intM)=[-2^(M-1),2^(M-1)-1]`. `uint = uint256` and `int = int256`.
- Interpretation: Solidity integer types are fixed-width, in 8-bit increments.
- Preconditions/scope: The signed range follows from the documented two's-complement representation and min/max accessors.
- Citations: `docs/types/value-types.rst` section "Integers", lines 36-56; `docs/types/value-types.rst` section "Bit operations", lines 64-68.

### INV-TYPE-003 - Checked Arithmetic Default

- Formal statement: If an arithmetic operation on integer type `T` outside an `unchecked` block produces a mathematical result not in `Range(T)`, execution reverts with a failing assertion, specifically `Panic(0x11)`.
- Interpretation: Overflow and underflow are checked by default.
- Preconditions/scope: Applies to Solidity 0.8.0 and later behavior documented in the current manual.
- Citations: `docs/types/value-types.rst` section "Integers", lines 51-57; `docs/control-structures.rst` section "Checked or Unchecked Arithmetic", lines 515-546; `docs/control-structures.rst` section "Panic via assert and Error via require", lines 631-637.

### INV-TYPE-004 - Shift Semantics

- Formal statement: For integer `x:T` and unsigned integer `y`, `type(x << y)=T`, `type(x >> y)=T`, `x << y` equals `x * 2^y` truncated to `T`, and `x >> y` equals `floor(x / 2^y)` truncated to `T`; no overflow checks are performed for shifts.
- Interpretation: Shifts use the left operand's type and arithmetic right shift rounds toward negative infinity.
- Preconditions/scope: The right operand must be unsigned; a signed right operand is a compilation error.
- Citations: `docs/types/value-types.rst` section "Shifts", lines 70-89.

### INV-TYPE-005 - Integer Division

- Formal statement: For integer operands, division returns an integer and rounds toward zero. Division by zero always causes `Panic(0x12)` and this check is not disabled by `unchecked`.
- Interpretation: Solidity integer division is truncating toward zero, with mandatory zero-division panic.
- Preconditions/scope: Literal division is different and may produce rational values.
- Citations: `docs/types/value-types.rst` section "Division", lines 111-127; `docs/control-structures.rst` section "Panic via assert and Error via require", lines 631-638.

### INV-TYPE-006 - Modulo Definition

- Formal statement: For integer operands `a,n` with `n != 0`, `a % n = a - n * q` where `q = int(a / n)` using Solidity integer division; the result has the sign of `a` or is zero. If `n=0`, execution causes `Panic(0x12)`.
- Interpretation: Modulo is remainder after division rounded toward zero.
- Preconditions/scope: Applies to integer operands.
- Citations: `docs/types/value-types.rst` section "Modulo", lines 129-142; `docs/control-structures.rst` section "Panic via assert and Error via require", lines 631-638.

### INV-TYPE-007 - Exponentiation Typing

- Formal statement: For exponentiation `a ** b`, `b` must have unsigned type, and `type(a ** b)=type(a)`. In the EVM, `0 ** 0 = 1`.
- Interpretation: The base controls the result type.
- Preconditions/scope: Overflow behavior follows checked or unchecked arithmetic mode.
- Citations: `docs/types/value-types.rst` section "Exponentiation", lines 144-158.

### INV-TYPE-008 - Address Conversion Rules

- Formal statement: `Implicit(address payable,address)` holds. `Implicit(address,address payable)` does not hold; conversion from `address` to `address payable` must use `payable(a)`. `payable(e)` is permitted for expressions of type `address` and contract type; for contract type it is permitted only if the contract can receive Ether, except `payable(0)`.
- Interpretation: Payability is explicit when moving from plain addresses to payable addresses.
- Preconditions/scope: Applies to current documented address conversion behavior.
- Citations: `docs/types/value-types.rst` section "Address", lines 187-211; `docs/types/conversion.rst` section "Addresses", lines 189-201.

### INV-TYPE-009 - Contract Type Representation And Members

- Formal statement: Every contract `C` defines a type. If `C inherits B`, then `Implicit(C,B)`. Contract values are explicitly convertible to and from `address`; their data representation is identical to `address` and ABI representation is `address`. `Members(C)` are the external functions of `C` plus state variables marked `public`. Contract types support no operators.
- Interpretation: Contract types are nominal but represented externally as addresses.
- Preconditions/scope: Explicit conversion to/from `address payable` is limited by receive/payable fallback conditions.
- Citations: `docs/types/value-types.rst` section "Contract Types", lines 392-428.

### INV-TYPE-010 - Fixed Bytes Access And Length

- Formal statement: For `x:bytesI` and integer `k`, if `0 <= k < I`, `x[k]` returns the `k`-th byte and is read-only; `x.length = I`.
- Interpretation: Fixed byte arrays support bounded read-only indexing.
- Preconditions/scope: `I` ranges from 1 through 32.
- Citations: `docs/types/value-types.rst` section "Fixed-size byte arrays", lines 432-451.

### INV-TYPE-011 - Number Literal Precision

- Formal statement: Number literal expressions retain arbitrary precision until converted to a non-literal type; operations among only number literal expressions do not overflow and integer literal division does not truncate.
- Interpretation: Literal arithmetic is mathematical until typed.
- Preconditions/scope: Ternary expressions and array subscripts are documented exceptions that do not preserve rational literal type behavior.
- Citations: `docs/types/value-types.rst` section "Rational and Integer Literals", lines 481-531.

### INV-TYPE-012 - Numeric Literal Underscore Semantics

- Formal statement: In a numeric literal, underscores are permitted only singly between two digits and are semantically erased before value interpretation.
- Interpretation: `123_000` has the same value as `123000`.
- Preconditions/scope: Applies to numeric literals.
- Citations: `docs/types/value-types.rst` section "Rational and Integer Literals", lines 496-500.

### INV-TYPE-013 - String Literal Domain

- Formal statement: Regular string literals contain only printable ASCII code points `0x20..0x7e` plus documented escape sequences. A regular string literal is implicitly convertible to `bytes1..bytes32` iff it fits, and to `bytes` and `string`.
- Interpretation: Regular string literals are byte-oriented and ASCII-limited unless escapes are used.
- Preconditions/scope: Unicode literals have separate rules.
- Citations: `docs/types/value-types.rst` section "String Literals and Types", lines 558-600.

### INV-TYPE-014 - Unicode Literal Domain

- Formal statement: A literal prefixed by `unicode` may contain any valid UTF-8 sequence and supports the same escape sequences as regular string literals.
- Interpretation: Unicode literals lift the regular string literal ASCII restriction.
- Preconditions/scope: Applies to literals with the `unicode` prefix.
- Citations: `docs/types/value-types.rst` section "Unicode Literals", lines 604-609.

### INV-TYPE-015 - Hexadecimal Literal Value

- Formal statement: A hexadecimal literal `hex"hh..."` or `hex'hh...'` denotes the byte sequence represented by the hexadecimal digits after removing allowed single underscores between byte boundaries; multiple hexadecimal literals separated by whitespace concatenate.
- Interpretation: Hex literals are byte literals, not strings.
- Preconditions/scope: Hexadecimal literals are not implicitly convertible to `string`.
- Citations: `docs/types/value-types.rst` section "Hexadecimal Literals", lines 616-629.

### INV-TYPE-016 - Enum Representation And Conversion

- Formal statement: For enum `E` with members `m0,...,m(k-1)`, `1 <= k <= 256`, representation maps `mi` to unsigned integer `i`. `default(E)=m0`. `Implicit(E,Integer)` and `Implicit(Integer,E)` are false; explicit integer-to-enum conversion checks the value is in `[0,k-1]` and otherwise causes `Panic(0x21)`.
- Interpretation: Enums are finite integer-backed types with checked explicit conversion from integers.
- Preconditions/scope: Applies to current enum semantics.
- Citations: `docs/types/value-types.rst` section "Enums", lines 635-649; `docs/control-structures.rst` section "Panic via assert and Error via require", lines 631-639.

### INV-TYPE-017 - User-Defined Value Type Isolation

- Formal statement: For `type C is V`, `C.wrap: V -> C` and `C.unwrap: C -> V` are the conversion functions. `C` has no operators or attached member functions, including `==`; explicit and implicit conversions between `C` and other types are disallowed except through `wrap` and `unwrap`. The data representation and ABI type of `C` are those of `V`.
- Interpretation: User-defined value types are zero-cost but type-isolated wrappers.
- Preconditions/scope: `V` must be a built-in value type.
- Citations: `docs/types/value-types.rst` section "User-defined Value Types", lines 693-710.

### INV-TYPE-018 - Function Type Implicit Conversion

- Formal statement: Function type `A` is implicitly convertible to function type `B` iff parameter types, return types, and internal/external kind are identical and `mutability(A)` is at least as restrictive as `mutability(B)`, with permitted conversions `pure -> view`, `pure -> nonpayable`, `view -> nonpayable`, and `payable -> nonpayable`. No other function type conversions are possible.
- Interpretation: Function type conversion preserves signature and only relaxes mutability as documented.
- Preconditions/scope: Uses the Solidity function type mutability ordering described in the function type section.
- Citations: `docs/types/value-types.rst` section "Function Types / Conversions", lines 806-818.

### INV-TYPE-019 - Function Type Callability And Panic

- Formal statement: Internal function values can only be called in the current code unit. External function values consist of an address and function signature and ABI-encode as `bytes24` outside Solidity. Calling an uninitialized internal function type variable, or one after `delete`, causes `Panic(0x51)`.
- Interpretation: Internal and external function values have different operational domains.
- Preconditions/scope: Current code unit includes inherited functions and internal library functions.
- Citations: `docs/types/value-types.rst` section "Function Types", lines 758-783 and 836-846; `docs/control-structures.rst` section "Panic via assert and Error via require", lines 631-643.

### INV-TYPE-020 - Reference Type Data Locations

- Formal statement: Every reference type expression has an explicit data location in `{memory, storage, calldata}`. `calldata` is non-modifiable and non-persistent. Reference types are structs, arrays, and mappings.
- Interpretation: Reference values are location-qualified.
- Preconditions/scope: `transient` is not currently a reference-type data location.
- Citations: `docs/types/reference-types.rst` section "Reference Types", lines 5-19; `docs/types/reference-types.rst` section "Data location", lines 23-60.

### INV-TYPE-021 - Reference Assignment Copy And Alias Rules

- Formal statement: Assignments between `storage` and `memory`, and assignments from `calldata`, create independent copies. Assignments from `memory` to `memory` create references. Assignments from `storage` to a local storage variable create references. All other assignments to `storage` copy.
- Interpretation: Location changes copy; selected same-location reference assignments alias.
- Preconditions/scope: Applies to reference types.
- Citations: `docs/types/reference-types.rst` section "Data location and assignment behavior", lines 64-80.

### INV-TYPE-022 - Array Type And Indexing

- Formal statement: `T[k]` is a fixed-size array of exactly `k` elements of type `T`; `T[]` is a dynamic-size array of elements of type `T`; indices are zero-based; for `a:T[k]`, `type(a[i])=T` when `0 <= i < k`.
- Interpretation: Array notation composes from element type outward.
- Preconditions/scope: General type restrictions still apply for mappings and publicly visible ABI parameters.
- Citations: `docs/types/reference-types.rst` section "Arrays", lines 119-148.

### INV-TYPE-023 - Array Bounds And Resizing

- Formal statement: Accessing an array, `bytesN`, or array slice out of bounds causes `Panic(0x32)`. Dynamic arrays can be resized only in storage. Memory dynamic arrays cannot be resized after allocation.
- Interpretation: Solidity enforces array bounds and restricts resizing by location.
- Preconditions/scope: Negative index is included in the documented panic condition where applicable.
- Citations: `docs/types/reference-types.rst` section "Arrays", lines 149-155; `docs/types/reference-types.rst` section "Array Members", lines 356-372; `docs/control-structures.rst` section "Panic via assert and Error via require", lines 631-642.

### INV-TYPE-024 - Bytes And String As Arrays

- Formal statement: `bytes` is a tightly packed dynamic byte array in calldata and memory; `string` is equal to `bytes` but does not allow length or index access.
- Interpretation: `string` and `bytes` share representation intent but expose different operations.
- Preconditions/scope: String byte access can be obtained by converting to `bytes`.
- Citations: `docs/types/reference-types.rst` section "`bytes` and `string` as Arrays", lines 163-186.

### INV-TYPE-025 - Memory Array Allocation

- Formal statement: `new T[](n)` creates a memory dynamic array of length `n`; its elements are initialized to `default(T)`; the length cannot later be changed.
- Interpretation: Memory dynamic arrays have runtime length fixed at allocation.
- Preconditions/scope: Applies to memory arrays created with `new`.
- Citations: `docs/types/reference-types.rst` section "Allocating Memory Arrays", lines 225-235.

### INV-TYPE-026 - Array Literal Type

- Formal statement: An array literal `[e1,...,en]` with `n >= 1` has type `B[n] memory`, where `B` is the type of the first expression in the list such that every other `ei` is implicitly convertible to `B`; if no such element type exists, the literal is a type error.
- Interpretation: The common base type of an array literal must be one of the element expression types.
- Preconditions/scope: Fixed-size memory arrays of different types are not convertible to each other.
- Citations: `docs/types/reference-types.rst` section "Array Literals", lines 254-330.

### INV-TYPE-027 - Array Slice Semantics

- Formal statement: For calldata array `x`, slice `x[start:end]` denotes the contiguous view with first element `x[start]` and last element `x[end-1]`; omitted `start` defaults to `0`, omitted `end` defaults to `x.length`. If `start > end` or `end > x.length`, execution throws an exception.
- Interpretation: Array slice indices are half-open and relative indexing starts at the slice start.
- Preconditions/scope: Array slices are currently implemented only for calldata arrays and exist only as intermediate expressions.
- Citations: `docs/types/reference-types.rst` section "Array Slices", lines 610-638.

### INV-TYPE-028 - Mapping Type Formation

- Formal statement: `mapping(K => V)` is well-formed iff `K` is a built-in value type, `bytes`, `string`, contract type, or enum type, and `V` is any Solidity type. Mapping, struct, array, and other user-defined or complex types are not permitted as `K`.
- Interpretation: Mapping keys are restricted; mapping values are unrestricted by this rule.
- Preconditions/scope: Optional key/value names affect ABI getter names only, not bytecode or contract functionality.
- Citations: `docs/types/mapping-types.rst` section "Mapping Types", lines 4-13 and 71-73.

### INV-TYPE-029 - Mapping Default And Non-Enumerability

- Formal statement: For mapping `m: mapping(K=>V)` and any `k in Range(K)` with no stored value, `m[k]=default(V)`. Mapping key data is not stored, only `keccak256`-based lookup data is used; mappings have no length and their keys cannot be enumerated.
- Interpretation: A mapping is a total virtual map with no iterable key set.
- Preconditions/scope: Extra data structures are required to enumerate assigned keys.
- Citations: `docs/types/mapping-types.rst` section "Mapping Types", lines 15-23; `docs/types/mapping-types.rst` section "Iterable Mappings", lines 138-145.

### INV-TYPE-030 - Mapping Location Restrictions

- Formal statement: A mapping can only have data location `storage`. Therefore, mappings are permitted as state variables, storage reference types in functions, or parameters for library functions, and are forbidden as parameters or return parameters of publicly visible contract functions. The same restriction applies recursively to arrays and structs containing mappings.
- Interpretation: Mapping values are storage-only in externally visible contract interfaces.
- Preconditions/scope: Library functions have a different internal ABI.
- Citations: `docs/types/mapping-types.rst` section "Mapping Types", lines 25-30.

### INV-TYPE-031 - Operator Common Type Selection

- Formal statement: For arithmetic or bit operator `op` applied to operands of types `A` and `B`: if `Implicit(B,A)`, compute in type `A`; else if `Implicit(A,B)`, compute in type `B`; else the operation is not allowed. The result type is the computation type except comparisons, whose result type is `bool`. Operators `**`, `<<`, and `>>` use the left operand type for computation and result.
- Interpretation: Binary operators do not search for an arbitrary third common type.
- Preconditions/scope: Literal operands `l` are first converted to `mobile(l)` unless both operands are literal numbers.
- Citations: `docs/types/operators.rst` section "Operators", lines 3-30.

### INV-TYPE-032 - Ternary Type And Evaluation

- Formal statement: In `c ? t : f`, if `c` evaluates to true, only `t` is evaluated; otherwise only `f` is evaluated. The result does not have rational number type; its type is determined from the two branch types using the operator common-type rule after mobile-type conversion if required.
- Interpretation: The ternary operator is selective in evaluation but not literal-rational preserving.
- Preconditions/scope: `c` must be Boolean-typed or otherwise accepted by Solidity expression rules.
- Citations: `docs/types/operators.rst` section "Ternary Operator", lines 31-46.

### INV-TYPE-033 - Delete Semantics

- Formal statement: `delete a` assigns `default(type(a))` to `a`; for dynamic arrays this is length zero, for static arrays each element is defaulted, and for structs all non-mapping members are recursively reset. `delete m` has no effect when `m` is a mapping, but `delete m[k]` resets the value at key `k`.
- Interpretation: `delete` is assignment to the type's initial value except that whole mappings cannot be cleared.
- Preconditions/scope: For reference variables, deleting the variable resets the variable itself, not necessarily the previously referred object.
- Citations: `docs/types/operators.rst` section "delete", lines 66-90.

### INV-TYPE-034 - Fixed Point Assignment Limitation

- Formal statement: Solidity fixed-point types `fixedMxN` and `ufixedMxN` may be declared, but values cannot be assigned to or from them in the documented current language support.
- Interpretation: Fixed-point declarations exist, but usable value assignment support is incomplete.
- Preconditions/scope: `M` is divisible by 8 and ranges from 8 through 256; `N` ranges from 0 through 80; `fixed` and `ufixed` alias `fixed128x18` and `ufixed128x18`.
- Citations: `docs/types/value-types.rst` section "Fixed Point Numbers", lines 161-176.
