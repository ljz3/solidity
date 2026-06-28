; INV-LAYOUT-019
; builder: ExecutionSMTObligation
; class: Transient storage runtime
; strategy: Execution obligations for transient storage lifetime, ownership, mutability, and revert behavior
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 19))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
