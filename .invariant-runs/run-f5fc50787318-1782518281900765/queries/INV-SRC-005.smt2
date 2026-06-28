; INV-SRC-005
; builder: FrontendStaticObligation
; class: Import symbol semantics
; strategy: Global namespace import-all, namespace import, and selective aliasing checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 5))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
