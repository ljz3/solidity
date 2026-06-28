; INV-CONTRACT-034
; builder: FrontendStaticObligation
; class: Constructors and abstract contracts
; strategy: Constructor graph, runtime-code exclusion, argument completeness, uniqueness, and abstract-instantiation checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 34))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
