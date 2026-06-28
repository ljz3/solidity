; INV-CONTRACT-007
; builder: FrontendStaticObligation
; class: Receive/fallback shape and dispatch
; strategy: Special-function declaration shape and dispatch obligation metadata
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 7))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
