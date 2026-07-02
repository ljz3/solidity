# Specgen Artifact

```specgen-data
{"artifact":{"fragment_ids":["INT30"],"invariant_id":"INT-I004","rationale":"The allowed evidence directly supports the invariant: short byte arrays of at most 31 bytes are left-aligned in the main slot with length*2 in the low byte, while long byte arrays use length*2+1 in the main slot and store data at keccak256(p). It also explicitly supports using the low bit to distinguish short from long encodings.","status":"accepted"},"artifact_id":"INT-I004","artifact_kind":"review"}
```
