; INV-TYPE-020
; builder: ExecutionSMTObligation
; class: Reference data locations and alias/copy
; strategy: Copy-vs-alias execution obligations for storage, memory, and calldata
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 20))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
