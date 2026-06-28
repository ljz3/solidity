; INV-SRC-017
; builder: AlgebraicSMTObligation
; class: CLI/HFL paths
; strategy: Base/include order, CLI normalization/stripping, and allowed path checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 17))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
