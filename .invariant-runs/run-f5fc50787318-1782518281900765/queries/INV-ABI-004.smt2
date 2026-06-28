; INV-ABI-004
; builder: FrontendStaticObligation
; class: ABI type projection
; strategy: Frontend ABI canonical type projection and dynamic/static classification
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 4))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
