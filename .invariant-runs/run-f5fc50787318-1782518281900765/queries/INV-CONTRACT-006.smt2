; INV-CONTRACT-006
; builder: FrontendStaticObligation
; class: Mutability restrictions
; strategy: Frontend mutability restrictions plus IR/staticcall obligation metadata
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 6))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
