; INV-YUL-015
; builder: AlgebraicSMTObligation
; class: Yul formal evaluation
; strategy: Algebraic obligations over formal block, statement, function-call, and conditional evaluation rules
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 15))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
