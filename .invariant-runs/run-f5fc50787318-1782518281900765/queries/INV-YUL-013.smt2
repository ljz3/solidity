; INV-YUL-013
; builder: FrontendStaticObligation
; class: Yul scoping, closures, value counts, type conversion
; strategy: Yul visibility, closure, shadowing, value count, and exact type matching checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 13))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
