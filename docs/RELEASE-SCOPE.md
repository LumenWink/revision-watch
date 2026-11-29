# Release scope and tradeoffs

| Area | This release | Deliberately not shipped |
| --- | --- | --- |
| First use | A truly empty workspace. Choose an isolated guide or make a project. The guide uses the real local queue, worker, database and stop; no simulated outcomes. | Hosted infrastructure, accounts and a preloaded demo impersonating live state. |
| Acquisition | A local publisher can enqueue a genuinely authorized envelope. The resident worker consumes it without per-notice approval. The earlier CLI also scans an explicit local notice folder. The browser can receive unverified pasted text or signed files. | Timed fetching of arbitrary web/RSS URLs, external notifications and monitoring guarantees. |
| Change scope | Project and field permissions for a deadline **extension**, anchored to both an explicit prior and proposed timestamp. | Shortening deadlines, accepting other fields by default or permitting the model to pick the write target. |
| Versioning | Stale/conflicting baselines hold; exact authorized replays don't silently rerun; an enrolled publisher can issue a fresh notice matching the current baseline. | Automatic retry of older body after a later event. That would require explicit predecessor identity/ordering and new replay/revocation tests. |
| Dates | Exact timezone-qualified timestamps and supported unambiguous English month-name forms. Inference reads original context. | Guessing missing date components, interpreting unanchored relative time or claiming general document understanding. |

## Why not automatically update from websites?

An HTTPS origin and response integrity are useful but not an authority to mutate a local deadline.
An RSS entry may be stale, incomplete or revised between checks. An HTTP 304 concerns the
selected representation, not all upstream activity. A future read-only collector should use
explicitly allowed destinations, separately bounded network egress, no recursive requests,
byte/time/frequency limits and auditable skipped, stale and failed states. It should produce only
**Needs verification** records and should not possess signing keys or a writer credential.
Fresh publisher authorization and the same deterministic operation gate would still be necessary.
We did not add a public network collector to the contest runtime.

References: [HTTP Semantics RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html),
[HTTP Message Signatures RFC 9421](https://www.rfc-editor.org/rfc/rfc9421.html),
[OWASP outbound-request design guidance](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html).
