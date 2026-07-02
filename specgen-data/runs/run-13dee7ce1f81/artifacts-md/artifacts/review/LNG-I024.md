# Specgen Artifact

```specgen-data
{"artifact":{"fragment_ids":["LNG255"],"invariant_id":"LNG-I024","rationale":"The allowed evidence directly supports the invariant's central point: narrow Solidity types can carry noncanonical high-order calldata bits, so semantically identical parameter values may produce different msg.data bytes and different keccak256(msg.data) results. This establishes the stated malleability risk for logic that relies on raw msg.data rather than canonicalized values.","status":"accepted"},"artifact_id":"LNG-I024","artifact_kind":"review"}
```
