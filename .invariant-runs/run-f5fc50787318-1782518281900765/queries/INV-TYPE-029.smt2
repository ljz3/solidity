; INV-TYPE-029
; builder: FrontendStaticObligation
; class: Mappings
; strategy: Mapping key restriction, default, non-enumerability, and storage-only location checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 29))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
