; INV-YUL-001
; builder: FrontendStaticObligation
; class: Yul syntax and literals
; strategy: Yul parser and SMT literal word obligation metadata
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 1))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(check-sat)
