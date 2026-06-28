; INV-GLOBAL-007
; builder: FrontendStaticObligation
; class: Hash and signature built-ins
; strategy: Static type and structural crypto builtin obligations
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 7))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
