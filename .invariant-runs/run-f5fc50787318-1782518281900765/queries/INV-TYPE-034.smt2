; INV-TYPE-034
; builder: FrontendStaticObligation
; class: Fixed point limitation
; strategy: Fixed/ufixed declaration and assignment rejection checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 34))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
