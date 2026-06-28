; INV-TYPE-017
; builder: FrontendStaticObligation
; class: Enums, UDVTs, and function types
; strategy: Enum, UDVT, and function-type frontend checks plus execution obligation metadata for panics
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 17))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
