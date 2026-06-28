; INV-CONTRACT-032
; builder: FrontendStaticObligation
; class: Inheritance and overriding
; strategy: C3 linearization, override eligibility, specifier, shadowing, and dynamic dispatch checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 32))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
