; INV-CALL-015
; builder: ExecutionSMTObligation
; class: Evaluation, scoping, unchecked, require, try target
; strategy: Frontend plus execution obligation metadata for order, lexical unchecked scope, eager require, and try targets
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 15))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(check-sat)
