; INV-CALL-004
; builder: FrontendStaticObligation
; class: Named calls and creation availability
; strategy: Named parameter matching and known creation target checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 4))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
