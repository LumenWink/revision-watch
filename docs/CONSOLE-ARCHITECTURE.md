# Local console architecture

> **V9 strict console:** source-only authenticated notices can produce read-only candidates;
> live writes also require independent finality and a matching already-effective operator-verified
> decision. See [V9 review-first scope](V9-REVIEW-FIRST.md). Older examples below are historical where they differ.


**Flow:** operator browser or local publisher → numeric loopback API or publisher CLI → SQLite
intake → separate bounded worker → authenticated scope and date checks → local semantic verdict →
permission and state checks inside the final write transaction → audit and evidence.

- Browser: same-origin JSON with CSRF token, numeric loopback Host, no cross-origin policy, restrictive
  CSP, fixed static files, text inserted as text. No external asset dependencies. The interface is not
  an authentication layer against software already running as the local user.
- Identity: per-project random key; a MAC binds the logical publisher, project and field IDs,
  declared purpose, expiry, and original bytes. A pasted or unauthenticated notice is held. A
  sandbox's synthetic publisher is labeled and cannot issue notices for a verified project.
- Content: scoped deterministic checks identify an eligible exact field with a unique old/new pair;
  deterministic normalization ignores guesses and keeps original source line indices. The local
  model can veto for contextual uncertainty. Original body digest and original evidence are retained.
- Write: only the authenticated field in its parent project may update; stop, permission, epoch,
  current baseline, and expiry are checked at the write transaction. Revocation quarantines affected
  queued work. A durable workspace stop revokes admission across all projects, including new project activation. A separate scoped stop affects one project. In either case, the stop marks active work for cancellation; the supervisor signals its
  isolated model process group and records observed exit. Recovery cannot resurrect admitted work;
  clearing the workspace latch leaves all projects stopped. Recovery and enablement are separate per-project actions.
- Runtime: one local serial worker can serve multiple independently authorized projects. No RSS,
  mail, crawler, external integration, accounts, or network model. Do not use as a multi-user server.
- Hold conditions: no autonomous retry after conflicts, prior-baseline mismatches, ambiguous dates
  or identical already-admitted bodies. Local files remain under the operator's responsibility.

For details on the original scenario CLI and shared semantics, see [AGENT.md](../AGENT.md).

## V5 observation and review lanes

**Signed lane:** enrolled publisher → envelope admission → project/field scope → deterministic date
and continuity checks → local model may veto → atomic state change, only if still authorized.

**Observation lane:** user-configured public HTTPS → isolated bounded GET → retained raw snapshot
and normalized visible-text comparison → optional read-only local model triage → evidence list
for human review. No conversion to an envelope, keys, model tools or business-write code path.
The worker shares the emergency-stop latch; fetch and model registration use a transaction that
serializes against stop. The two recovered permissions are still explicit and separate.

**Human review lane:** after a hold has already reached terminal state, an operator can search the
original evidence metadata or append one closure receipt. Resolution never touches jobs or fields,
does not enqueue anything, and cannot rewrite the signed digest. V4 databases migrate additively.

## V6 workspace and one-use revision path

A read-only transaction joins projects, their normalized UTC milestones, recent commits and review
counts. Schedule CSV encodes operator-provided labels as inert spreadsheet text and excludes
credentials and full evidence. Public review closures are append-only rows under a different
table than authenticated notices.

Earlier changes are disabled by default. The operator stores a one-use, field-specific grant
nonce bound to the current field revision and expiry. The enrolled publisher's fresh MAC covers
that binding as well as the source and exact notice bytes. The worker checks a future earlier date,
a seven-day cap, explicit policy and semantic case. Commit rechecks nonce, both expiries, baseline,
current permission and stop, then atomically changes one field and retires the grant. Duplicate
notice bytes, a stopped queue, and a closed review are never a route back to write intent.
