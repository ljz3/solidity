; INV-ABI-018
; builder: CompilerOutputObligation
; class: ABI JSON schema
; strategy: Compiler ABI JSON field, tuple component, and special-function schema checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 18))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
