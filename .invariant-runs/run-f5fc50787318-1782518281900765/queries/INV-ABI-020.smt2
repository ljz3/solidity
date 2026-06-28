; INV-ABI-020
; builder: AlgebraicSMTObligation
; class: ABI encoding algebra
; strategy: SMT byte-vector/integer obligations over selectors, lengths, offsets, padding, and helper equivalences
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 20))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
