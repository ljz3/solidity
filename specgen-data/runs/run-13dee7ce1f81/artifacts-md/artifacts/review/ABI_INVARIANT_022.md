# Specgen Artifact

```specgen-data
{"artifact":{"fragment_ids":["ABI20"],"invariant_id":"ABI_INVARIANT_022","rationale":"ABI20 directly supports the invariant: indexed event arguments of static types up to 32 bytes are included directly with normal padding or sign-extension, while complex or dynamic-length indexed arguments such as arrays, string, bytes, and structs use the Keccak hash of their special in-place encoding rather than the raw encoded value. The fragment also supports the associated consequence that such hashed indexed values are searchable but not decodable unless the queried value is known.","status":"accepted"},"artifact_id":"ABI_INVARIANT_022","artifact_kind":"review"}
```
