; INV-GLOBAL-011
; builder: CompilerOutputObligation
; class: type(...) introspection
; strategy: Compiler output and frontend obligations for names, code values, interface ID, and integer bounds
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 11))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
