# Strict finality experiment (local console)

V8 is an opt-in **second credential**, but a required second attestation for any strict-project automatic write. The source-MAC envelope alone never authorizes one, even in an existing strict project. A previously unqueued body can later be presented with both proofs; queued or processed authenticated work is subject to existing deduplication and is not silently replayed. An expired/future/revoked/mismatched proof is held for human review, not retried automatically.

The second HMAC credential is independent of the source-MAC credential by enrollment and by wire domain. It is not public-key signing or protection from the local verifier administrator, who can read both private credentials. The signer must decide that the notice is operative; the software cannot establish that a publisher's claim is truthful. The model remains a required veto and can mistakenly hold or agree. Independent deterministic checks and the database transaction still determine exact scope, time, current revision, and permission. No public watcher can issue either credential or make a schedule write. The sandbox retains its local synthetic workflow and cannot enroll a strict finality credential. The standalone `agent.py` is a legacy isolated prototype, not the strict console write entry point.

## Operator and issuer

After creating a new strict project in the private local console, establish second credential ownership with an independently trusted authorized issuer. Do **not** paste a credential into the browser or notice. With a private externally generated 32-byte binary keyfile (regular file, mode 0600), enroll it once:

```sh
python3 console_core.py --root WORKSPACE enroll-finality PROJECT_ID FINALITY.key
```

In Settings enable the project/field only after establishing the trust. The CLI's existing `create-envelope` creates the source-MAC layer. An independent finality issuer confirms the exact date pair, scope, baseline revision number and immediate or already-effective status, then wraps that file:

```sh
python3 finality.py --keyfile FINALITY.key --envelope NOTICE.source \
  --project PROJECT_ID --field FIELD_ID --old OLD_ISO --new NEW_ISO \
  --revision REVISION --effective-at EFFECTIVE_UNIX --expires-at EXPIRY_UNIX \
  --confirm-operative > NOTICE.dual
```

The two times are integer Unix seconds; both source and finality expirations must still be valid. The command canonicalizes explicitly supplied ISO timestamps to UTC, takes the digest of the original body bytes, and does **not** infer a decision from notice prose. Use the console's signed envelope upload for `NOTICE.dual`. A scoped earlier revision additionally requires a fresh one-use field grant. Obtain its opaque binding locally with `console_core.py --root WORKSPACE advance-binding PROJECT_ID FIELD_ID`, give it privately to the trusted issuer, and pass it as `--advance-nonce` to the finality signer. The source envelope also must be created after the grant so it carries the existing source binding. Later changes should omit that attestation option.

To revoke a credential, use `console_core.py --root WORKSPACE revoke-finality PROJECT_ID`. Revocation disables that project, cancels/quarantines outstanding work, clears grants, and permanently retires the credential fingerprint within the workspace; the private workspace is not a secure erasure service. To resume, enroll a different key and explicitly enable permissions. The emergency stop independently revokes running/queued authority and survives restart; it is not cryptographic rotation of still-valid, never-admitted future proofs. Empty registries and prior V7 artifacts are unchanged outside this experimental checkout.
