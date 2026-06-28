; INV-GLOBAL-008
; builder: AlgebraicSMTObligation
; class: erc7201 formula
; strategy: Algebraic mask and offset shape obligation with concrete Keccak delegated to runtime checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 8))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
