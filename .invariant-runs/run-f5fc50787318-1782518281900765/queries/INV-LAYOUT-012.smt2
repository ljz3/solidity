; INV-LAYOUT-012
; builder: CompilerOutputObligation
; class: Layout stability and JSON shape
; strategy: Storage layout JSON shape and storage interface classification checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 12))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
