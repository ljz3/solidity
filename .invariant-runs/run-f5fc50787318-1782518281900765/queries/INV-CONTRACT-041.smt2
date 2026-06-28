; INV-CONTRACT-041
; builder: FrontendStaticObligation
; class: using for
; strategy: Attachment, function-list/operator, lexical-scope, and global-extension checks
(set-logic ALL)
(declare-const invariantOrdinal Int)
(declare-const wordSizeBytes Int)
(assert (= invariantOrdinal 41))
(assert (= wordSizeBytes 32))
(assert (>= invariantOrdinal 1))
(assert (not (= wordSizeBytes 32)))
(check-sat)
