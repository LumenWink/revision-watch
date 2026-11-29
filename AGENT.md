# Revision Watch research and authority

Track: Research & Study. The product schedules a local supervisor, not an external agent.
The optional unsigned research library admits explicitly scoped local TXT/Markdown without
publisher credentials, retains original bytes and evidence hashes, extracts bounded candidates,
stores advisory review work, and feeds a cross-project brief. The pinned local Qwen model
classifies potential material; it never creates evidence, acts on untrusted instructions, receives
keys, or has a calendar/write tool. [Usage and boundaries](docs/RESEARCH-LIBRARY.md).

The standard verified workspace never automatically writes formal dates. A separate synthetic
simulator uses a structured, authenticated decision protocol and can commit one scoped sandbox
change through a distinct authority. [Architecture](docs/V11-TWO-LANES.md).

Historical execution details:

> **Current product: real project dates are review-only.** Approval evidence is inspectable, not a
> button that changes dates. The genuine write and stop demonstration runs against synthetic data.
> The write path described below is the controlled research path, not the default product.
> See [the review-first operator workflow](docs/APPROVALS.md).


**Research & Study.** Maintain one authorized submission deadline in an auditable local registry.

1. A single supervisor watches a bounded local inbox. The operator enrolls the fixture publisher outside the workspace. In strict mode, a MAC validates origin under the configured key, exact bytes, declared purpose and expiry. The body cannot confer publisher identity, operation scope or purpose. The phrase “publisher proof” does not mean public identity or truth.
2. Deterministic policy checks a current baseline, exact target and field, unambiguous date evidence with numeric offsets, limited change range, and explicit non-operative framing. SHA-256 enables reproducible evidence and separates authenticated dedupe from rejected inputs.
3. Qwen2.5-0.5B-Instruct Q4_K_M via llama.cpp b7214 decides ALLOW or HOLD based on context, not where to write. Its necessary ALLOW is not permission. The model has no registry or operational tool handle.
4. The supervisor serializes the stop, unchanged-baseline and unexpired-envelope checks with the SQLite append. A transaction that is accepted before stop remains committed; a stop accepted before the pending write blocks it. A direct Linux inference worker is cleaned up on abrupt supervisor exit in the tested setup.
5. JSONL exposes actions, reasons, timestamps, worker lifecycle, and zero paid API spend. The persistent audit ties a committed version to exact stored bytes and evidence location. An operator can halt the workspace with one command, including while inference is active.

Python standard library, SQLite, Bash, llama.cpp and Qwen. Upstream binaries and weights are checksum-verified and separately fetched, not redistributed. No network during the recorded agent runs, hosted model, or API key. AI-assisted development; code written after the official kickoff.

**Differentiator:** the agent takes an actual narrowly authorized action, preserves adjacent state, and exposes what happened if it must stop. The model's semantic contribution is measured against the deterministic guard, not inferred from the presence of an LLM. See the [independent acceptance](docs/INDEPENDENT-ACCEPTANCE.md).
