; INV-CONTRACT-016
; builder: FrontendStaticObligation
; class: Interfaces
; strategy: Interface restrictions and virtuality checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 16))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
