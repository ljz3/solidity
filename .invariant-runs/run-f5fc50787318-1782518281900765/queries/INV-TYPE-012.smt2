; INV-TYPE-012
; builder: FrontendStaticObligation
; class: Literals
; strategy: Literal parsing, precision, underscores, string/unicode/hex domains, and conversion checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 12))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
