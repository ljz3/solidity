; INV-SRC-021
; builder: AlgebraicSMTObligation
; class: URL imports
; strategy: URL prefix treatment and file:// stripping checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 21))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
