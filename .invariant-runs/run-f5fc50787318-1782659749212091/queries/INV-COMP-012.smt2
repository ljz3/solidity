; INV-COMP-012
; builder: YulOptimizerObligation
; class: Yul optimizer semantic/store contracts
; strategy: Yul optimizer SMT-equivalence or store-state obligation after documented prerequisites
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 12))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(check-sat)
