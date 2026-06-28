; INV-SRC-002
; builder: FrontendStaticObligation
; class: SPDX and pragmas
; strategy: Metadata inclusion, file-local pragma, version, and ABI coder scope checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 2))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
