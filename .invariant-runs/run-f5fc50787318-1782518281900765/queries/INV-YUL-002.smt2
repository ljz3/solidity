; INV-YUL-002
; builder: FrontendStaticObligation
; class: Yul syntax and literals
; strategy: Yul parser and SMT literal word obligation metadata
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 2))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
