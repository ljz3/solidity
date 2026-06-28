; INV-TYPE-032
; builder: ExecutionSMTObligation
; class: Operators, ternary, delete
; strategy: Common-type, selective ternary evaluation, and delete-effect obligations
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 32))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
