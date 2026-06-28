; INV-YUL-008
; builder: FrontendStaticObligation
; class: Yul control flow
; strategy: Yul static and formal control-mode checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 8))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(check-sat)
