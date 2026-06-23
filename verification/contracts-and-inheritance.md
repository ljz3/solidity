# Contract And Inheritance Invariants

These invariants cover visibility, getters, mutability, special functions, errors, constants, interfaces, libraries, overriding, constructors, and linearization.

## Definitions

- `C <: B` means contract `C` inherits from base contract or interface `B`.
- `visible_D(x)` means member `x` is visible in derived contracts.
- `ABIExt(f)` is the external ABI type signature of function `f`.
- `Getter(v)` is the compiler-generated getter for a public state variable `v`.
- `lin(C)` is the C3-linearized inheritance order for `C`, starting from the most base-ward contract where cited.
- `mut(f) in {pure, view, nonpayable, payable}` is function state mutability.

### INV-CONTRACT-001 - State Variable Visibility

- Formal statement: A `public` state variable is readable externally through an automatically generated getter and directly readable internally from storage; no setter is generated. An `internal` state variable is accessible only in its defining contract and derived contracts and is the default state-variable visibility. A `private` state variable is not visible in derived contracts.
- Interpretation: `public` affects getter generation, not external write access.
- Preconditions/scope: Visibility does not imply confidentiality of on-chain data.
- Citations: `docs/contracts/visibility-and-getters.rst` section "State Variable Visibility", lines 11-32.

### INV-CONTRACT-002 - Function Visibility

- Formal statement: `external` functions are in the contract interface and callable via transactions or other contracts but not by internal call syntax `f()`; `public` functions are in the interface and callable internally or externally; `internal` functions are callable only from the current contract or derived contracts and are not externally accessible; `private` functions are not visible in derived contracts.
- Interpretation: Visibility determines both ABI exposure and internal accessibility.
- Preconditions/scope: External functions can be called internally through `this.f()`.
- Citations: `docs/contracts/visibility-and-getters.rst` section "Function Visibility", lines 33-64.

### INV-CONTRACT-003 - Getter Externality

- Formal statement: For every public state variable `v`, the compiler creates `Getter(v)` with external visibility. Internal access `v` evaluates to the state variable; external access `this.v()` evaluates to the getter function call.
- Interpretation: A public state variable name denotes different things internally and externally.
- Preconditions/scope: Applies to compiler-generated getters.
- Citations: `docs/contracts/visibility-and-getters.rst` section "Getter Functions", lines 116-145.

### INV-CONTRACT-004 - Public Array Getter Element Selection

- Formal statement: For a public state variable of array type, the generated getter returns individual elements selected by index arguments; it does not return the whole array.
- Interpretation: Whole-array return requires a user-written function.
- Preconditions/scope: Byte arrays are excepted in the documented complex getter omission rule for struct members.
- Citations: `docs/contracts/visibility-and-getters.rst` section "Getter Functions", lines 160-190 and 211-224.

### INV-CONTRACT-005 - View Function Modification Prohibition

- Formal statement: A `view` function promises not to modify state. The following are state modifications: writing storage or transient storage state variables, emitting events, creating contracts, using `selfdestruct`, sending Ether via calls, calling a non-`view`/non-`pure` function, using low-level calls, or inline assembly containing certain opcodes.
- Interpretation: `view` is a compile-time restriction and, for external calls on Byzantium-or-newer EVM targets, enforced by `STATICCALL`.
- Preconditions/scope: Library `view` functions use `DELEGATECALL` and do not have a runtime `STATICCALL` check.
- Citations: `docs/contracts/functions.rst` section "View Functions", lines 161-185 and 197-209.

### INV-CONTRACT-006 - Pure Function Read Prohibition

- Formal statement: A `pure` function promises neither to read nor modify state. In addition to all `view`-forbidden modifications, state reads include reading storage or transient storage state variables, reading balances, accessing `block`, `tx`, or `msg` members except `msg.sig` and `msg.data`, calling a non-`pure` function, or inline assembly containing certain opcodes.
- Interpretation: `pure` is stricter than `view`.
- Preconditions/scope: The EVM can enforce non-modification via `STATICCALL`, but not non-reading.
- Citations: `docs/contracts/functions.rst` section "Pure Functions", lines 215-258.

### INV-CONTRACT-007 - Receive Function Shape And Dispatch

- Formal statement: A contract has at most one receive function, declared exactly as `receive() external payable { ... }` without the `function` keyword; it has no arguments and no returns. It is executed for calls with empty calldata; if absent and a payable fallback exists, that fallback is used for plain Ether transfers; if neither exists, such Ether receipt throws.
- Interpretation: The receive function is the primary empty-calldata Ether entry point.
- Preconditions/scope: The receive function may be virtual, override, and have modifiers.
- Citations: `docs/contracts/functions.rst` section "Receive Ether Function", lines 284-324.

### INV-CONTRACT-008 - Fallback Function Shape And Dispatch

- Formal statement: A contract has at most one fallback function, declared either `fallback() external [payable]` or `fallback(bytes calldata input) external [payable] returns (bytes memory output)`. It executes when no other function matches the selector, or when no data was supplied and no receive function exists. It can receive Ether only if marked `payable`.
- Interpretation: Fallback is the unmatched-call entry point.
- Preconditions/scope: The parameterized fallback returns raw bytes without ABI encoding or padding.
- Citations: `docs/contracts/functions.rst` section "Fallback Function", lines 359-377.

### INV-CONTRACT-009 - Function Overload ABI Collision

- Formal statement: A contract may contain multiple functions with the same name only if parameter types differ, but it is a compile-time error for two externally visible overloads to differ by Solidity types while having identical external ABI types.
- Interpretation: ABI-visible overloads must remain externally distinguishable.
- Preconditions/scope: Return parameters do not participate in overload resolution.
- Citations: `docs/contracts/functions.rst` section "Function Overloading", lines 473-523; `docs/contracts/functions.rst` section "Overload resolution and Argument matching", lines 524-533.

### INV-CONTRACT-010 - Overload Resolution Uniqueness

- Formal statement: Overload candidates are functions in the current scope for which every supplied argument can be implicitly converted to the expected type. Resolution succeeds iff exactly one candidate exists; otherwise it fails.
- Interpretation: Ambiguous or absent overload matches are type errors.
- Preconditions/scope: Return parameters are ignored for resolution.
- Citations: `docs/contracts/functions.rst` section "Overload resolution and Argument matching", lines 524-552.

### INV-CONTRACT-011 - Custom Error Inheritance And Construction

- Formal statement: Errors cannot be overloaded or overridden, but they are inherited. An error instance can be constructed only in a `revert` statement or as the second argument to `require`.
- Interpretation: Custom error declarations are inheritable names with restricted instantiation sites.
- Preconditions/scope: The same error may be defined in multiple distinct scopes.
- Citations: `docs/contracts/errors.rst` section "Custom Errors", lines 49-57.

### INV-CONTRACT-012 - Custom Error Catch Boundary

- Formal statement: An error can be caught only when it comes from an external call; reverts in internal calls or in the same function cannot be caught.
- Interpretation: `try`/`catch` is external-call scoped.
- Preconditions/scope: Error data still propagates to callers.
- Citations: `docs/contracts/errors.rst` section "Custom Errors", lines 58-61.

### INV-CONTRACT-013 - Constant And Immutable Storage Exclusion

- Formal statement: Every occurrence of a `constant` or `immutable` variable in source is replaced by its underlying value or construction-time value in code, and the compiler reserves no storage slot for it; a `constant` cannot be assigned a transient storage slot.
- Interpretation: Constants and immutables are not normal storage-resident state variables.
- Preconditions/scope: Immutable variables reserve 32 bytes at access sites even when their type could fit in fewer bytes.
- Citations: `docs/contracts/constant-state-variables.rst` section "Constant and Immutable State Variables", lines 9-29.

### INV-CONTRACT-014 - Constant Expression Restrictions

- Formal statement: A `constant` variable must be assigned at declaration to a compile-time constant expression. Expressions accessing storage, blockchain data, execution data, or external contracts are disallowed, except the documented built-ins `keccak256`, `sha256`, `ripemd160`, `ecrecover`, `addmod`, and `mulmod` are allowed.
- Interpretation: Constant initialization is compile-time evaluable under a restricted expression language.
- Preconditions/scope: Some memory-allocation side effects are allowed as documented.
- Citations: `docs/contracts/constant-state-variables.rst` section "Constant", lines 61-76.

### INV-CONTRACT-015 - Immutable Assignment Window

- Formal statement: An `immutable` variable may be assigned during construction time and may change any number of times before deployment; after deployment its value is permanent. Assignments are allowed only in expressions that cannot execute after creation.
- Interpretation: Immutability begins at deployment, not declaration.
- Preconditions/scope: Reading before explicit assignment is allowed because variables have default values.
- Citations: `docs/contracts/constant-state-variables.rst` section "Immutable", lines 78-112.

### INV-CONTRACT-016 - Interface Restrictions

- Formal statement: An interface cannot implement functions, inherit from contracts, declare constructors, declare state variables, or declare modifiers; all declared functions must be `external`. Interfaces may inherit from other interfaces.
- Interpretation: Interfaces are limited to ABI-representable declarations.
- Preconditions/scope: Future versions might lift some restrictions; this invariant is current-doc scoped.
- Citations: `docs/contracts/interfaces.rst` section "Interfaces", lines 9-22 and 36-44.

### INV-CONTRACT-017 - Interface Function Virtuality

- Formal statement: Every function declared in an interface is implicitly `virtual`; an overriding function can itself be overridden again only if it is marked `virtual`.
- Interpretation: Interface functions begin override chains but do not force subsequent virtuality.
- Preconditions/scope: Interface override keyword requirements are version-dependent in part and separately documented.
- Citations: `docs/contracts/interfaces.rst` section "Interfaces", lines 36-42; `docs/contracts/inheritance.rst` section "Function Overriding", lines 339-349.

### INV-CONTRACT-018 - Library Delegatecall Context

- Formal statement: A public or external state-modifying library function call executes library code by `DELEGATECALL` in the calling contract's context; `this` points to the calling contract, and the calling contract's storage is accessible only through explicitly supplied storage references.
- Interpretation: Libraries reuse code without owning independent state for such calls.
- Preconditions/scope: Direct calls without `DELEGATECALL` are allowed only for `view` or `pure` library functions.
- Citations: `docs/contracts/libraries.rst` section "Libraries", lines 9-21 and 121-128.

### INV-CONTRACT-019 - Internal Library Function Inclusion

- Formal statement: Internal library functions called from a contract, and all functions called from those internal library functions, are included in the calling contract at compile time and use regular `JUMP` calls instead of `DELEGATECALL`.
- Interpretation: Internal library calls follow the internal calling convention.
- Preconditions/scope: Types stored in memory are passed by reference in this convention.
- Citations: `docs/contracts/libraries.rst` section "Libraries", lines 30-47.

### INV-CONTRACT-020 - Library Structural Restrictions

- Formal statement: A library cannot have state variables, cannot inherit or be inherited, cannot receive Ether, and cannot be destroyed.
- Interpretation: Libraries are stateless reusable code units with restricted contract features.
- Preconditions/scope: Current-doc behavior; the docs note restrictions might be lifted later.
- Citations: `docs/contracts/libraries.rst` section "Libraries", lines 208-215.

### INV-CONTRACT-021 - Library Selector Convention

- Formal statement: The selector for an external library function is the first four bytes of the Keccak-256 hash of an internal Solidity signature schema. Storage pointer arguments are ABI-encoded as `uint256` storage slots; non-storage ABI-supported types use regular ABI identifiers.
- Interpretation: Library external selectors are not generally the same convention as the contract ABI.
- Preconditions/scope: Applies to external calls to public or external library functions.
- Citations: `docs/contracts/libraries.rst` section "Function Signatures and Selectors in Libraries", lines 220-244.

### INV-CONTRACT-022 - Polymorphic Dispatch

- Formal statement: For an internal or external function call with name and parameter types `(n,Ts)`, Solidity dispatch executes the implementation of `(n,Ts)` in the most derived contract in the inheritance hierarchy, provided the override chain is explicitly enabled by `virtual` and `override`.
- Interpretation: Overridden functions are dynamically selected by most-derived implementation.
- Preconditions/scope: Applies to functions participating in valid override chains.
- Citations: `docs/contracts/inheritance.rst` section "Inheritance", lines 4-14.

### INV-CONTRACT-023 - Base Internal Calls Are Internal

- Formal statement: In an inheriting contract, `ContractName.f(...)` and `super.f(...)` are internal calls to base implementations; `super.f(...)` uses `JUMP`, not an EVM message call.
- Interpretation: Calling base functions does not leave the current call frame.
- Preconditions/scope: `super` follows the flattened inheritance hierarchy.
- Citations: `docs/contracts/inheritance.rst` section "Inheritance", lines 16-30.

### INV-CONTRACT-024 - State Variable Shadowing Error

- Formal statement: A derived contract may declare state variable `x` only if no visible state variable named `x` exists in any base contract; otherwise compilation is an error.
- Interpretation: State variable shadowing through inheritance is forbidden.
- Preconditions/scope: Applies to visible base state variables.
- Citations: `docs/contracts/inheritance.rst` section "Inheritance", lines 28-30.

### INV-CONTRACT-025 - Function Override Eligibility

- Formal statement: A base function can be overridden only if it is marked `virtual`; the overriding function must use `override`.
- Interpretation: Function override chains are opt-in at both base and derived declarations.
- Preconditions/scope: Interface functions are automatically considered virtual.
- Citations: `docs/contracts/inheritance.rst` section "Function Overriding", lines 244-249 and 339-343.

### INV-CONTRACT-026 - Override Visibility And Mutability Narrowing

- Formal statement: An overriding function may change visibility only from `external` to `public`. Mutability may change only along `nonpayable -> view`, `nonpayable -> pure`, or `view -> pure`; `payable` cannot change to any other mutability.
- Interpretation: Overrides may become more restrictive in mutability and less restrictive only for external-to-public visibility.
- Preconditions/scope: Applies to function overriding.
- Citations: `docs/contracts/inheritance.rst` section "Function Overriding", lines 247-253.

### INV-CONTRACT-027 - Multiple-Base Override Specifier

- Formal statement: If a contract inherits the same function signature from multiple most-derived base contracts without a unique override, the overriding declaration must explicitly list all such bases in `override(Base1,...,BaseN)`.
- Interpretation: Ambiguous inherited functions require explicit override resolution.
- Preconditions/scope: The formal exception for common-base override paths is documented separately.
- Citations: `docs/contracts/inheritance.rst` section "Function Overriding", lines 274-330.

### INV-CONTRACT-028 - Public State Variable Function Override

- Formal statement: A public state variable may override an external function iff the parameter and return types of the function match the generated getter for the variable. A public state variable itself cannot be overridden.
- Interpretation: Getter generation can satisfy an external virtual function contract.
- Preconditions/scope: Applies to public state variables overriding external functions.
- Citations: `docs/contracts/inheritance.rst` section "Function Overriding", lines 352-374.

### INV-CONTRACT-029 - Constructor Initialization And Deployment

- Formal statement: Before constructor code executes, state variables are initialized to their inline specified values or to defaults. After the constructor runs, final runtime code is deployed; that runtime code excludes constructor code and internal functions only called from the constructor.
- Interpretation: Construction has a distinct initialization phase and deployment phase.
- Preconditions/scope: If no constructor is declared, the default constructor is equivalent to `constructor() {}`.
- Citations: `docs/contracts/inheritance.rst` section "Constructors", lines 438-458.

### INV-CONTRACT-030 - Base Constructor Argument Completeness

- Formal statement: If a derived contract has base constructors with parameters, it must provide all required arguments either in the inheritance list or in modifier-style in the derived constructor; specifying both is an error. If any base constructor arguments remain unspecified, the derived contract must be abstract.
- Interpretation: Concrete contracts must fully initialize all base constructors exactly once.
- Preconditions/scope: Further derived contracts may supply arguments left unspecified by abstract bases.
- Citations: `docs/contracts/inheritance.rst` section "Arguments for Base Constructors", lines 492-545.

### INV-CONTRACT-031 - C3 Linearization And Base Order

- Formal statement: Solidity uses C3 linearization for the directed acyclic graph of base classes. Direct bases in an `is` directive must be listed from most base-like to most derived; linearization can reject inconsistent graphs.
- Interpretation: Base order is semantically significant.
- Preconditions/scope: Solidity's order is the reverse of Python's base-order convention.
- Citations: `docs/contracts/inheritance.rst` section "Multiple Inheritance and Linearization", lines 551-586.

### INV-CONTRACT-032 - Constructor Execution Linearization

- Formal statement: In a contract with multiple constructors in its inheritance hierarchy, constructors execute in linearized order, regardless of the order in which their arguments are written in the inheriting contract's constructor.
- Interpretation: Argument syntax order does not determine base constructor execution order.
- Preconditions/scope: Applies to valid inheritance linearizations.
- Citations: `docs/contracts/inheritance.rst` section "Multiple Inheritance and Linearization", lines 588-592.

### INV-CONTRACT-033 - Same-Name Inheritance Exceptions

- Formal statement: Due to inheritance, a contract may contain multiple definitions sharing the same name only for function overloading, virtual function overriding, external virtual function overriding by state variable getters, virtual modifier overriding, and event overloading.
- Interpretation: Other same-name inherited member collisions are not permitted by the documented rule.
- Preconditions/scope: Applies to same-name definitions caused by inheritance.
- Citations: `docs/contracts/inheritance.rst` section "Inheriting Different Kinds of Members of the Same Name", lines 632-642.

### INV-CONTRACT-034 - Constructor Uniqueness

- Formal statement: A constructor is optional, and at most one constructor is allowed per contract; constructor overloading is not supported.
- Interpretation: Contracts have zero or one constructor.
- Preconditions/scope: Constructors are declared with the `constructor` keyword in current Solidity.
- Citations: `docs/contracts/creating-contracts.rst` section "Creating Contracts", lines 15-19.

### INV-CONTRACT-035 - Abstract Contract Instantiation

- Formal statement: A contract must be marked `abstract` if at least one function is unimplemented or if not all base constructor arguments are provided. An abstract contract cannot be instantiated directly, even if it implements all defined functions.
- Interpretation: `abstract` blocks direct creation and is mandatory for incomplete implementations or constructor argument sets.
- Preconditions/scope: A derived contract that fails to implement inherited unimplemented functions must also be abstract.
- Citations: `docs/contracts/abstract-contracts.rst` section "Abstract Contracts", lines 9-17 and 28-45.

### INV-CONTRACT-036 - Modifier Inheritance And Override Eligibility

- Formal statement: Function modifiers are inheritable contract properties and may be overridden by derived contracts only if marked `virtual`.
- Interpretation: Modifier override chains use explicit virtuality like functions.
- Preconditions/scope: Detailed modifier overriding rules are in the inheritance modifier-overriding section.
- Citations: `docs/contracts/function-modifiers.rst` section "Function Modifiers", lines 9-16; `docs/contracts/inheritance.rst` section "Modifier Overriding (deprecated)", lines 380-431.

### INV-CONTRACT-037 - Modifier Placeholder Insertion

- Formal statement: In a modifier body, each placeholder statement `_` is replaced by the modified function body; if `_` appears multiple times, the function body is inserted at each occurrence and the function returns the value of the final occurrence.
- Interpretation: A modifier can execute the modified function body zero, one, or multiple times depending on placeholder placement and control flow.
- Preconditions/scope: A modifier must specify where the modified function runs by using `_` unless it intentionally never executes it.
- Citations: `docs/contracts/function-modifiers.rst` section "Function Modifiers", lines 107-127.

### INV-CONTRACT-038 - Modifier Evaluation Order And Return Flow

- Formal statement: Multiple modifiers on one function are evaluated in the order written. An explicit `return` from a modifier or modified function body leaves only the current modifier or function body; control then continues after `_` in the preceding modifier.
- Interpretation: Modifier wrapping has ordered, nested control flow.
- Preconditions/scope: An explicit `return;` from a modifier does not alter the function's return values; if the function body is not executed, return variables keep default values.
- Citations: `docs/contracts/function-modifiers.rst` section "Function Modifiers", lines 101-124.

### INV-CONTRACT-039 - Modifier Argument Visibility Boundary

- Formal statement: Modifiers cannot implicitly access or change the arguments or return values of the functions they modify; such values can be passed only explicitly at modifier invocation. Symbols visible from the function are visible in modifier argument expressions, but symbols introduced in the modifier are not visible in the function.
- Interpretation: Modifier parameter flow is explicit from function to modifier.
- Preconditions/scope: Applies to modifier arguments and modified function bodies.
- Citations: `docs/contracts/function-modifiers.rst` section "Function Modifiers", lines 101-105 and 129-132.

### INV-CONTRACT-040 - Using-For Attachment Semantics

- Formal statement: `using A for B` attaches functions `A` as member functions to type `B`, or as operators to user-defined value type `B`. Member functions receive the receiver object as their first parameter; operator functions receive operands as parameters.
- Interpretation: `using for` rewrites member/operator syntax to function calls with explicit receiver/operands.
- Preconditions/scope: The directive is valid at file level or at contract level inside a contract.
- Citations: `docs/contracts/using-for.rst` section "Using For", lines 9-18.

### INV-CONTRACT-041 - Using-For Library And Function List Rules

- Formal statement: If `A` is a library name, all non-private library functions are attached as member functions. If `A` is a list of functions with no operator aliases, each function may be a library or free function and `B` must be implicitly convertible to its first parameter. If an operator alias is specified, the function must be a global pure free function and `B` must be a user-defined value type.
- Interpretation: `using for` has different well-formedness rules for library-wide, member-list, and operator forms.
- Preconditions/scope: Private library functions can be specified only when `using for` occurs inside a library.
- Citations: `docs/contracts/using-for.rst` section "Using For", lines 19-50.

### INV-CONTRACT-042 - Using-For Scope And Global Extension

- Formal statement: A `using A for B;` directive is active only in the current contract or source-unit scope, including functions in that scope, and has no effect outside it. If used at file level for a file-level user-defined type defined in the same file, adding `global` attaches the functions/operators everywhere the type is available.
- Interpretation: `using for` is lexical by default and can be globally attached only for same-file file-level user-defined types.
- Preconditions/scope: Inside contracts, `using L for *;` attaches library functions to all types in that contract scope.
- Citations: `docs/contracts/using-for.rst` section "Using For", lines 30-33 and 91-101.

### INV-CONTRACT-043 - External Library Call Copy Boundary

- Formal statement: Every external library call is an actual EVM function call; passing memory or value types copies them, including the `self` receiver. No copy is performed only for storage reference variables or internal library function calls.
- Interpretation: `using for` member syntax over external library functions does not avoid external-call copying.
- Preconditions/scope: Applies to external library calls.
- Citations: `docs/contracts/using-for.rst` section "Using For", lines 198-202.
