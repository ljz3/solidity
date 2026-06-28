; INV-CALL-016
; builder: ExecutionSMTObligation
; class: Exceptions and error dispatch
; strategy: Execution obligation metadata for revert atomicity, bubbling, panic codes, catch dispatch, and state effects
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 16))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
