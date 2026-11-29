# V11 private two-lane candidate

| | Natural-language research (A) | Structured decision lab (B) |
|---|---|---|
| Input | Independently supplied signed notices from existing bounded intake | Separate synthetic authority’s signed snapshot with explicit enrollment for one sandbox field |
| Proves | Origin and integrity under a local publisher role, not truth | Attestation under a laboratory role, not unseen external state |
| Output | Durable review tasks, cited evidence and conflicts; formal dates stay unchanged | Bounded synthetic deadline extension and durable one-use receipt |
| AI | Pinned local model, no keys or write tools | No model invoked |
| Production writing | Disabled in verified workspaces | No production adapter or real-scope enrollment |

Two copies of the same narrative are not an independent source, even if one is serialized as JSON. Sandbox fields explicitly enrolled for structured decisions stop accepting natural-language writes. Isolated examples in other fields are unaffected.

## Structured lifecycle

A trusted local operator enrolls a separate 32-byte key for an enabled synthetic sandbox field. No web endpoint confers enrollment or mints proof. The initial generation is sequence 1, predecessor null, version 1. Each subsequent generation is chained to the preceding packet hash. Fixed, bounded canonical fields identify project and field, decision identity and version, operation, effective status, exact old/new instants, baseline revision and current freshness. An already-seen generation cannot be used again. A same-generation divergence is latched for operator investigation; a gap quarantines outstanding pending work. A final terminal state cannot be resurrected as the same decision; a distinct successor starts at version 1 only after the prior decision is terminal.

Current active status with an extension operation is necessary but insufficient. Inside one SQLite transaction, the worker rechecks the latest received head, authentication, bounded freshness, effective time, stop and permissions, exact baseline and field revision, one use and a positive future extension at most 90 days. Only that field can change. If pause, replacement, revocation or stop is accepted before the write, it prevents that write; if the write commits first, it remains in audit. The lab does not claim to know about an external revocation not received. It does not preapprove future-effective heads: the producer has to send a fresh valid current generation. Report circulation never writes. Restart quarantines pending feed work, and duplicate intake never re-arms it. Whole signed packet SHA and canonical body SHA have different evidence roles.

## Run the lab

Run **python3 demo/replay_structured_lab.py** on the tested Linux host. It uses the ordinary local console and worker, explicitly without a model. Observe approval without writing, a fresh active successor, one exact SQLite revision and duplicate suppression. The test creates and cleans up temporary synthetic workspaces and credentials only.

## Preconditions for a real authority

Structured fields alone are insufficient. Before any live adapter, verify definition and enforcement of status, version lineage, applicability, timing and revocation against the real authority. If the external destination cannot use a version-conditional commit or equivalent consistency mechanism, explicitly bound and test the remaining race instead of claiming atomic safety. Read-only use can remain valuable even where that contract is unavailable.
