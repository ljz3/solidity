; INV-TYPE-023
; builder: ExecutionSMTObligation
; class: Fixed bytes, arrays, bytes/string, memory arrays, slices
; strategy: Frontend plus execution obligations for indexing, lengths, bounds, allocation, and slices
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 23))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
