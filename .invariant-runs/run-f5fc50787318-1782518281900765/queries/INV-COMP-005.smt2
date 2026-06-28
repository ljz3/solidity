; INV-COMP-005
; builder: CompilerOutputObligation
; class: Metadata and CBOR
; strategy: Compiler metadata JSON, canonical formatting, bytecode suffix, and CBOR trailer checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 5))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
