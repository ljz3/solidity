; INV-SRC-011
; builder: AlgebraicSMTObligation
; class: VFS and import resolution
; strategy: VFS identity, callback failure, Standard JSON key, direct/relative classification, and relative algorithm checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 11))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
