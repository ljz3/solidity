; INV-CONTRACT-038
; builder: FrontendStaticObligation
; class: Modifiers
; strategy: Modifier inheritance, placeholder insertion, evaluation order, and return-flow obligation metadata
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 38))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
