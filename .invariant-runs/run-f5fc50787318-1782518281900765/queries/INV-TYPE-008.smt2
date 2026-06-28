; INV-TYPE-008
; builder: FrontendStaticObligation
; class: Address and contract types
; strategy: Conversion, inheritance convertibility, ABI/address representation, and member checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 8))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
