; INV-GLOBAL-005
; builder: AlgebraicSMTObligation
; class: addmod and mulmod
; strategy: Integer obligation over arbitrary-precision intermediate arithmetic and non-zero modulus
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 5))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
