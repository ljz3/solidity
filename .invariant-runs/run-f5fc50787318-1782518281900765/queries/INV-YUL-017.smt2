; INV-YUL-017
; builder: AlgebraicSMTObligation
; class: Yul formal evaluation
; strategy: Algebraic obligations over formal block, statement, function-call, and conditional evaluation rules
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 17))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
