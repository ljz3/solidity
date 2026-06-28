; INV-CONTRACT-021
; builder: CompilerOutputObligation
; class: Libraries
; strategy: Library call, selector convention, restriction, and copy-boundary compiler/runtime checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 21))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
