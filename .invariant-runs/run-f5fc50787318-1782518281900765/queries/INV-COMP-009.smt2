; INV-COMP-009
; builder: YulOptimizerObligation
; class: Yul optimizer semantic/store contracts
; strategy: Yul optimizer SMT-equivalence or store-state obligation after documented prerequisites
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 9))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
