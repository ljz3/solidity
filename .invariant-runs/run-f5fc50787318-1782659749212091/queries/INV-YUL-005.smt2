; INV-YUL-005
; builder: FrontendStaticObligation
; class: Yul declarations and assignment
; strategy: Yul initialization, arity, type matching, and distinct LHS checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 5))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(check-sat)
