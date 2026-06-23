# Control Flow And Error Invariants

These invariants cover Solidity calls, creation, scoping/defaults, checked arithmetic blocks, exceptions, and `try`/`catch`.

## Definitions

- `State` is the persistent EVM state affected by a call frame and its sub-calls.
- `revert(d)` aborts execution with error data `d`.
- `Panic(c)` is the built-in panic error with code `c`.
- `Error(s)` is the built-in `Error(string)` error.
- A low-level operation is one of `call`, `delegatecall`, `staticcall`, `send`, or `callcode` where the cited docs include it.
- `Eval(e)` is expression evaluation; `Stmt_i` are statements in syntactic order.

### INV-CALL-001 - Internal Calls Are Jumps

- Formal statement: An internal function call in the current contract instance is compiled as an EVM jump, not a message call; memory is not cleared by the call.
- Interpretation: Internal calls share the current call frame.
- Preconditions/scope: Only functions of the same contract instance can be called internally.
- Citations: `docs/control-structures.rst` section "Internal Function Calls", lines 38-61.

### INV-CALL-002 - External Calls Are Message Calls

- Formal statement: Calls of the form `this.g(...)` or `c.g(...)`, where `c` is a contract instance, are external calls implemented as EVM message calls rather than jumps.
- Interpretation: Calling through `this` changes internal dispatch into external message-call dispatch.
- Preconditions/scope: `this` external calls cannot be used in a constructor because the contract is not created yet.
- Citations: `docs/control-structures.rst` section "External Function Calls", lines 65-77.

### INV-CALL-003 - External Arguments Copied To Memory

- Formal statement: For every external call to a function of another contract, all function arguments are copied to memory.
- Interpretation: External ABI call preparation materializes arguments in memory.
- Preconditions/scope: Applies to external calls to other contracts.
- Citations: `docs/control-structures.rst` section "External Function Calls", lines 75-77.

### INV-CALL-004 - Named Call Argument Matching

- Formal statement: A named-argument call `{p_i: a_i}` is valid only if the provided names coincide with the callee parameter names; the order of the named arguments is irrelevant.
- Interpretation: Named calls are matched by parameter name, not position.
- Preconditions/scope: Applies to function call arguments enclosed in `{}`.
- Citations: `docs/control-structures.rst` section "Function Calls with Named Parameters", lines 166-172.

### INV-CALL-005 - Contract Creation Code Availability

- Formal statement: If contract `C` creates contract `D` with `new D(...)`, the full code of `D` must be known when `C` is compiled; recursive creation dependencies are impossible.
- Interpretation: Creation targets are compile-time-known contract definitions.
- Preconditions/scope: Applies to contract creation through Solidity `new`.
- Citations: `docs/control-structures.rst` section "Creating Contracts via new", lines 216-221.

### INV-CALL-006 - New Value Option And Failure

- Formal statement: Solidity `new D{value: v}(args)` may send Ether with creation, but Solidity `new` provides no option to limit gas. If creation fails, an exception is thrown.
- Interpretation: Contract creation supports value transfer but not a gas option in this syntax.
- Preconditions/scope: Failure includes out-of-stack, insufficient balance, or other creation problems.
- Citations: `docs/control-structures.rst` section "Creating Contracts via new", lines 249-253.

### INV-CALL-007 - Salted Creation Address Inputs

- Formal statement: With creation option `salt:s`, the created address is computed from `(creator address, s, creation bytecode, constructor arguments)` and not from the creator nonce.
- Interpretation: `CREATE2`-style creation permits precomputing the address independently of intervening creations.
- Preconditions/scope: The salt value is `bytes32`.
- Citations: `docs/control-structures.rst` section "Salted contract creations / create2", lines 257-275.

### INV-CALL-008 - Statement Order And Short-Circuit Guarantees

- Formal statement: Solidity guarantees execution of statements in syntactic order and Boolean short-circuiting for `&&` and `||`; the evaluation order of child expressions of one expression-tree node is otherwise not specified.
- Interpretation: Side-effect ordering is guaranteed across statements and short-circuit operands, but not among arbitrary sibling subexpressions.
- Preconditions/scope: The unspecified part is also recorded in `ambiguities.md`.
- Citations: `docs/types/value-types.rst` section "Booleans", lines 23-31; `docs/control-structures.rst` section "Order of Evaluation of Expressions", lines 321-328.

### INV-CALL-009 - Default Values

- Formal statement: A declared variable initially has `default(T)`, whose byte representation is all zeros. `default(bool)=false`; `default(uintM)=0`; `default(intM)=0`; statically sized arrays and `bytes1..bytes32` default elementwise; dynamically sized arrays, `bytes`, and `string` default to empty; `default(enum E)` is its first member.
- Interpretation: Solidity variables always begin in a well-defined zero state.
- Preconditions/scope: Applies to declared variables before explicit assignment.
- Citations: `docs/control-structures.rst` section "Scoping and Declarations", lines 421-435.

### INV-CALL-010 - Solidity Local Scope

- Formal statement: A local variable declared in a block is visible from immediately after its declaration until the end of the smallest containing `{}` block; a variable declared in a `for` initialization part is visible until the end of that `for` loop. Parameter-like variables are visible in the following code block.
- Interpretation: Solidity follows C99-style block scoping with a `for`-initializer special case.
- Preconditions/scope: Items declared outside code blocks are visible before their declaration.
- Citations: `docs/control-structures.rst` section "Scoping and Declarations", lines 436-449.

### INV-CALL-011 - Unchecked Block Scope

- Formal statement: An `unchecked { S }` block changes arithmetic overflow and underflow behavior only for statements syntactically inside `S`; called functions do not inherit unchecked behavior. `unchecked` blocks cannot be nested and cannot replace a block.
- Interpretation: Unchecked arithmetic is lexically scoped.
- Preconditions/scope: Division and modulo by zero are still checked.
- Citations: `docs/control-structures.rst` section "Checked or Unchecked Arithmetic", lines 525-555; `docs/types/value-types.rst` section "Division", lines 121-127; `docs/types/value-types.rst` section "Modulo", lines 141-142.

### INV-CALL-012 - Exception State Reversion

- Formal statement: A state-reverting exception undoes all state changes made in the current call and all its sub-calls and reports an error to the caller.
- Interpretation: Solidity exceptions are atomic for the affected call tree.
- Preconditions/scope: Catching behavior is governed by `try`/`catch` invariants below.
- Citations: `docs/control-structures.rst` section "Error handling: Assert, Require, Revert and Exceptions", lines 585-599; `docs/control-structures.rst` section "Panic via assert and Error via require", lines 710-719.

### INV-CALL-013 - Exception Bubbling Exceptions

- Formal statement: If a sub-call throws, the exception bubbles automatically unless caught by `try/catch`; exceptions to bubbling are `send`, `call`, `delegatecall`, and `staticcall`, which return `false` as their first return value instead.
- Interpretation: Low-level calls report failure by status rather than throwing in Solidity.
- Preconditions/scope: Non-existent accounts return `true` for low-level call success as part of EVM design.
- Citations: `docs/control-structures.rst` section "Error handling: Assert, Require, Revert and Exceptions", lines 593-604.

### INV-CALL-014 - Panic Codes

- Formal statement: The compiler uses `Panic(uint256)` with documented codes: `0x01` for false `assert`, `0x11` for checked arithmetic overflow/underflow, `0x12` for division or modulo by zero, `0x21` for invalid enum conversion, `0x22` for incorrectly encoded storage byte array access, `0x31` for `.pop()` on empty array, `0x32` for out-of-bounds or negative index, `0x41` for excessive memory allocation or too-large array, and `0x51` for calling a zero-initialized internal function variable; `0x00` is generic compiler-inserted panic.
- Interpretation: Panic error codes classify internal invariant violations.
- Preconditions/scope: The list is the documented Solidity compiler-generated panic list.
- Citations: `docs/control-structures.rst` section "Panic via assert and Error via require", lines 614-644.

### INV-CALL-015 - Require Overloads

- Formal statement: `require(false)` reverts with empty error data; `require(false,string s)` reverts with `Error(s)`; `require(false,error e)` reverts with custom error `e`. All `require` arguments are evaluated unconditionally before `require` executes.
- Interpretation: `require` is a normal function-like construct with eager argument evaluation.
- Preconditions/scope: If the condition is true, no revert occurs, but non-condition arguments may already have produced side effects.
- Citations: `docs/control-structures.rst` section "Panic via assert and Error via require", lines 645-655 and 681-685; `docs/control-structures.rst` section "`revert`", lines 787-793.

### INV-CALL-016 - Revert Forms

- Formal statement: `revert()` aborts with empty error data; `revert(string s)` aborts with ABI-encoded `Error(s)`; `revert CustomError(args)` aborts with ABI-encoded custom error data.
- Interpretation: Revert statements/functions define the error payload returned to the caller.
- Preconditions/scope: Custom errors are passed as direct statement arguments without parentheses around `revert`.
- Citations: `docs/control-structures.rst` section "`revert`", lines 729-746; `docs/control-structures.rst` section "`revert`", lines 793-801.

### INV-CALL-017 - Revert-Require Equivalence Without Side Effects

- Formal statement: `if (!condition) revert(e);` is semantically equivalent to `require(condition,e)` only when the arguments to `revert` and `require` have no side effects.
- Interpretation: Eager `require` argument evaluation prevents unconditional equivalence in the presence of side effects.
- Preconditions/scope: Applies to user-visible behavior including side effects.
- Citations: `docs/control-structures.rst` section "`revert`", lines 753-785 and 787-791.

### INV-CALL-018 - Try Target Restriction

- Formal statement: The expression after `try` must represent an external function call or contract creation; errors in evaluating that expression are not caught, only reverts inside the external call or creation itself are caught.
- Interpretation: `try`/`catch` does not wrap arbitrary pre-call expression evaluation.
- Preconditions/scope: Return variables declared in the optional `returns` clause match the external call return types.
- Citations: `docs/control-structures.rst` section "`try`/`catch`", lines 812-862.

### INV-CALL-019 - Catch Clause Dispatch

- Formal statement: `catch Error(string)` handles revert reason strings; `catch Panic(uint)` handles panics; `catch (bytes)` handles unmatched signatures, decoding errors for error messages, or empty error data; `catch {}` is equivalent to an unbound low-level catch when error data is ignored.
- Interpretation: Catch clauses dispatch by encoded error form.
- Preconditions/scope: To catch all cases, a low-level `catch (bytes)` or `catch {}` clause is required.
- Citations: `docs/control-structures.rst` section "`try`/`catch`", lines 863-888.

### INV-CALL-020 - Try Success And Catch State Effects

- Formal statement: If execution reaches a `catch` block, state-changing effects of the external call have been reverted. If execution reaches the `try` success block, those effects were not reverted.
- Interpretation: `try`/`catch` separates reverted external effects from successful external effects.
- Preconditions/scope: The `try` statement itself can still revert due to decoding failures or missing low-level catch clauses.
- Citations: `docs/control-structures.rst` section "`try`/`catch`", lines 892-908.

