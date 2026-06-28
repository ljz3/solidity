; INV-CALL-009
; builder: AlgebraicSMTObligation
; class: Default values
; strategy: SMT obligation over default(T) and compiler initialization checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 9))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
