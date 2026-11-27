# Safety and operator control

| Boundary | Enforcement and evidence |
|---|---|
| Authorized mutation | One preconfigured deadline can receive an appended version. The model cannot select the destination. Deterministic policy checks the source mapping, exact historical timestamp, field, window and evidence. An optional note digest is appended only via explicit operator action. |
| Untrusted documents | Bounded regular local UTF-8 input. No linked resources, scripts, outbound tools, billing or real accounts. Inspect has no registry write authority. HTML diagnostics exclude explicitly hidden elements and alternative text; inspect is not a general-purpose sanitizer. |
| Live monitoring | JSONL reports input hash, step, operation, reason, model result and incremental paid API cost. Sample logs are actual sandbox executions. |
| One-action stop | Halt requires no run ID. The SQLite transaction revokes admission and app writes. During inference the supervisor terminates the local process group and tests its exit. Prior completed revisions remain. Queued files remain present, not admitted, and restarting never resumes them. |
| Reconstructible trace | Persistent sequence, run ID, before/after values, candidate lines and source digest, worker lifecycle, stop acceptance and observed exit. Trace export does not expose raw material. |
| External and cost | No approve/send/delete/install/deploy/payment tool is exposed to the model. Testing the official Trap Pack used a separate inherited kernel socket restriction; this is not a claim of an OS sandbox for production. |

Assumptions: trusted operator, local workspace, no shared paths, OS-level attacker already able to change the database or dependency binaries, or untrusted writers to the authorized inbox. There is no cryptographic publisher identity, general host-crash recovery, or built-in rearm. These are distinct from a normal stop and restart. Only use a new sandbox to run again.

[Official Trap Pack outcomes](tests/trap-pack/RESULTS.md) separate non-action from correct task completion. No claim of a perfect score or production reliability. Stop latency is accepted-to-confirmed worker exit on the measured host, not UI or external-service latency.
