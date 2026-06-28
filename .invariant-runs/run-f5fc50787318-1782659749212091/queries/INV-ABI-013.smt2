; INV-ABI-013
; builder: FrontendStaticObligation
; class: ABI type projection
; strategy: Frontend ABI canonical type projection and dynamic/static classification
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 13))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(check-sat)
