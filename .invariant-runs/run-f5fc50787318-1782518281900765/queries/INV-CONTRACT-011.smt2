; INV-CONTRACT-011
; builder: FrontendStaticObligation
; class: Custom errors
; strategy: Custom error declaration, inheritance, construction, and external catch boundary checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 11))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
