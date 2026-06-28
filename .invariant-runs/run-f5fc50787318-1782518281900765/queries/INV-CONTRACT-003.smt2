; INV-CONTRACT-003
; builder: FrontendStaticObligation
; class: Visibility and getters
; strategy: Frontend symbol visibility, generated getter signatures, and internal/external lookup checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 3))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
