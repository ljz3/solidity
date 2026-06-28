; INV-CONTRACT-015
; builder: CompilerOutputObligation
; class: Constants and immutables
; strategy: Storage exclusion, immutable patching, and constant-expression compiler-output checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 15))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
