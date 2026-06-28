; INV-SRC-019
; builder: AlgebraicSMTObligation
; class: Remappings
; strategy: Remapping match, domain limitation, and priority checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 19))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
