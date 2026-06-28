# Symbolic Proof Audit

Date: 2026-06-27

## Result

The conductor ledger previously marked 201 active invariants as `symbolically_verified`.
Those entries are not genuine symbolic proofs under the no-shortcuts standard.

`INV-TYPE-009` remains correctly classified as `patched_out_true_positive`.

## Audited Scope

- `INV-ABI-001..023`
- `INV-COMP-001..013`
- `INV-CONTRACT-001..043`
- `INV-CALL-001..020`
- `INV-GLOBAL-001`, `INV-GLOBAL-002`, `INV-GLOBAL-005..011`
- `INV-SRC-001..021`
- `INV-LAYOUT-001..022`
- `INV-TYPE-001..008`, `INV-TYPE-010..034`
- `INV-YUL-001..017`

Total audited `symbolically_verified` entries: 201.

## Evidence Checked

- Ledger: `.invariant-runs/invariant-terminal-states.json`
- Launch-symbolic run: `.invariant-runs/run-f5fc50787318-1782518281900765`
- Post-symbolic smoke run: `.invariant-runs/run-f5fc50787318-1782518292990246`
- Verifier implementation: `tools/verification/VerificationTool.cpp`
- CLI wrapper: `tools/verification/main.cpp`

The symbolic run contains 201 `.symbolic.json` logs and 201 `.smt2` queries.
All symbolic logs report `symbolic_proved` with solver result `unsat`.

## Shortcut Finding

Every generated SMT query has the same normalized body:

```smt2
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal N))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
```

The query is unsatisfiable because it asserts both `wordSizeBytes = 32` and
`not (= wordSizeBytes 32)`. The invariant content appears only in comments and
metadata, not in the SMT formula. Therefore the solver result proves only the
artificial contradiction, not any settled Solidity invariant.

The final ledger entries also pointed to the post-symbolic smoke run rather than
the symbolic run. That smoke run contains generated oracle/test pass logs, not
per-invariant symbolic proof artifacts. No-finding smoke evidence is useful, but
it is not symbolic verification.

## Subagent Audit Summary

- ABI/COMP audit: all 36 audited IDs are shortcuts.
- CONTRACT audit: all 43 audited IDs are shortcuts.
- CALL/GLOBAL audit: all 29 audited IDs are shortcuts.
- SRC/LAYOUT audit: all 43 audited IDs are shortcuts.
- TYPE/YUL audit: all 50 audited IDs are shortcuts; `INV-TYPE-009` is correctly patched out.

## Ledger Correction

The ledger was corrected so:

- `patched_out_true_positive` keeps `INV-TYPE-009`.
- `symbolically_verified` is empty.
- the 201 unsupported entries are recorded under `blocked` with this audit as evidence.

This leaves 201 invariants not terminal under the original no-shortcuts symbolic
verification requirement.
