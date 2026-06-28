; INV-CONTRACT-010
; builder: FrontendStaticObligation
; class: Overload rules
; strategy: ABI collision and unique overload resolution checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 10))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
