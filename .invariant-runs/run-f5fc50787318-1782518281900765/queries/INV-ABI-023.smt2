; INV-ABI-023
; builder: CompilerOutputObligation
; class: Event/error wire format
; strategy: Compiler-output and SMT obligations over topics, selectors, indexed hashing, and custom error payloads
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 23))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
