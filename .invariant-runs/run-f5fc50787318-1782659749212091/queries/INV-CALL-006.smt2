; INV-CALL-006
; builder: ExecutionSMTObligation
; class: Contract creation semantics
; strategy: Execution SMT obligation metadata for creation failure, value, salt, and constructor inputs
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 6))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(check-sat)
