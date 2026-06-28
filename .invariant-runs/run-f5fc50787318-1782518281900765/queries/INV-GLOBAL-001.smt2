; INV-GLOBAL-001
; builder: AlgebraicSMTObligation
; class: Unit suffixes
; strategy: Algebraic literal multiplier obligations
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 1))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
