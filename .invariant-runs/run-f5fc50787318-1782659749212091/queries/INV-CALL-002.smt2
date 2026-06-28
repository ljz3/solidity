; INV-CALL-002
; builder: ExecutionSMTObligation
; class: Internal/external calls
; strategy: Execution obligation metadata for jump vs message call behavior and memory copying
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 2))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(check-sat)
