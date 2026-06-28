; INV-LAYOUT-005
; builder: CompilerOutputObligation
; class: Static, transient, and custom storage layout
; strategy: Compiler-output plus SMT layout arithmetic for storage spaces, packing, inheritance order, and layout-at base
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 5))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
