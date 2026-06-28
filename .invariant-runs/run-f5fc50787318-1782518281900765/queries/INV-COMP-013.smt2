; INV-COMP-013
; builder: YulOptimizerObligation
; class: Yul optimizer structural contracts
; strategy: Yul AST pass obligations for uniqueness, normal form, removal scope, and retained side effects
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 13))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
