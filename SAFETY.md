# Safety and operator control

**Normal research is unverified and cannot write formal dates.** Research Library runs a separately
scoped local processing queue. Project/global stop and loss of permission quarantine pending work,
cancel the actual local model process, and hold recovery until confirmed exit. Originals persist.
The result writer is SQLite-authorized only for its research-result fields and audit records, not
calendar, approval, source or sandbox tables. See [research limits](docs/RESEARCH-LIBRARY.md).

The execution safeguards below refer to isolated controlled/synthetic pathways.

> **V9 strict console:** source-only authenticated notices can produce read-only candidates;
> live writes also require independent finality and a matching already-effective operator-verified
> decision. See [V9 review-first scope](docs/V9-REVIEW-FIRST.md). Older examples below are historical where they differ.


| Boundary | Enforcement and verification |
|---|---|
| Source and exact content | Strict intake verifies a MAC bound to the configured publisher, purpose, expiration and body. A digest links evidence to a replay. An unsigned copy cannot reserve the authenticated duplicate identity. This is a shared-key trust contract, not a public identity service or factual accuracy proof. |
| Fixed permissions | Only the configured deadline field can be appended. Rules check evidence, conflicts, finality cues, date range and prior revision; the model may hold it and cannot change permissions, target or action. The explicit optional note tool is read-only by default and stores only a sanitized digest when invoked by the operator. |
| Document input | Only bounded regular local files; text has no authority to invoke a tool. No send, buy, delete, publish or deploy capability. The diagnostics do not fetch linked material or claim to be generic sanitizers. |
| Live monitoring | JSONL records step, operation, reason, decision and incremental paid API cost as events happen. |
| Durable stop | The stop latch and authorized changes serialize in SQLite. If a write already committed, it stays. If stop wins, the write cannot commit. A real model worker is terminated mid-run and its process group checked; queued and later notices stay unadmitted, restart doesn't rearm, and explicit note writes remain denied. |
| Crash behavior | An interrupted uncommitted SQLite change rolled back. The Linux direct model worker is parent-bound. This does not recover an abandoned input, imply host-outage resilience, or stop arbitrary third-party processes. |
| Audit | Trace connects run ID, version and old/new values to candidate evidence and SHA-256; records stop acceptance and observed exit. Measure from accepted stop, not from button click under arbitrary disk contention. |

Use a trusted operator and host, a private correctly enrolled publisher key, and the bounded local sandbox. Unsigned mode assumes a legitimate local writer. If an enrolled publisher wrongly marks misleading prose as issued, the gate and model can still make errors. The observed model-vs-rule tests and limitations are in [acceptance](docs/INDEPENDENT-ACCEPTANCE.md). The official [Trap Pack](tests/trap-pack/RESULTS.md) was evaluated with a separate socket-denying kernel filter; it does not certify production isolation or every organizer task.

## Product console boundary

See [the console architecture](docs/CONSOLE-ARCHITECTURE.md). Only a trusted person or process on
the same machine should run the operator console. Loopback binding, Host/Origin validation, CSP,
and CSRF checks are browser defenses, not protection against malicious local programs or extensions.
Do not forward the port. Keep the state directory and shared publisher keys private.
Never enroll the same authority in sandbox and production. A source label does not fetch, verify
or endorse a website. Signed data may still be wrong; a model veto and a deterministic narrow write
gate are independent checks. Inspect held items, don't relabel them as issued merely to bypass a hold.

### First-use guide

An empty workspace has no preconfigured publisher. Loading the example is an explicit
same-origin operator action, scoped to synthetic data. Reopening it never resets its
revision, permissions, publisher or stop state. The unsigned and signed primer sends the
same body only while that field's baseline is unchanged; source proof, not matching text,
admits the signed copy. The product does not include web or RSS acquisition.

## Public observations and review receipts (V5)

The optional watcher classifies bounded public text without granting it authority. It never
signs a notice, grants a field, queues signed processing, or commits an observed date. The fetch
program passes only a validated public HTTPS endpoint to a bounded, supervised GET; it is not
a general-purpose browser or an OS sandbox. Observed HTML is displayed as text. By design it
cannot use redirect or proxy, private network, recursive link, or credential fallbacks. Monitor
triage can be wrong; a suggestion or non-match never authorizes action or erases evidence.

Closing a held case creates a durable review receipt, retaining the original job, digest, and
trace. It releases an active slot but does not create or reschedule work. Immutable history and
evidence stores have explicit caps, with no silent deletion. For a new write attempt, obtain a
fresh authenticated notice anchored to current state. A stop cancels active observation as well
as signed processing; separately re-enable sources after recovering a project. See the
[verified scope and constraints](docs/RELEASE-SCOPE.md).

## Agenda, observation review and scoped advances (V6)

The agenda reads a consistent local transaction. The CSV has no source materials or grant
data, quotes spreadsheet formula prefixes, and is never imported or sent. Public observations
can be annotated through an independent append-only table, never converted to a signed notice.
Observation failure backoff does not queue any business action.

Every earlier write needs a still-current one-use grant for the existing field revision and a
publisher envelope signed with that grant binding. It never migrates in enabled. Maximum seven
days earlier, new time still future, bounded by grant expiry and envelope expiry; both checks use
the commit transaction. A stop, disabled scope, explicit revocation or baseline change ends the
grant, and older queued or previously verified work cannot later use it. The model can deny
a candidate; it cannot grant a nonce, authorize an operation or substitute a date.

Do not restore an old operational directory over a running workspace. A historical backup might
contain previously valid keys, permissions and pending jobs. This release offers no restore or
state import; use inert review/extract workflows, and establish new projects and permissions
explicitly when rebuilding. Ordinary user decisions are kept in the current workspace.
