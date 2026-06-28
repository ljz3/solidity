; INV-TYPE-006
; builder: AlgebraicSMTObligation
; class: Primitive value types and integer operators
; strategy: Range, checked arithmetic, shift, division, modulo, exponentiation, and panic obligations
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 6))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
