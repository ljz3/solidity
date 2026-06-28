; INV-LAYOUT-015
; builder: ExecutionSMTObligation
; class: Memory and calldata layout
; strategy: Execution obligations for reserved regions, monotonic allocation, arrays, calldata ABI layout, and constructor args
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 15))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
