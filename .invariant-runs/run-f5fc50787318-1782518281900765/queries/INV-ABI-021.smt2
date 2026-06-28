; INV-ABI-021
; builder: AlgebraicSMTObligation
; class: Packed encoding
; strategy: Bounded SMT obligations for in-place and array element packing
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 21))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
