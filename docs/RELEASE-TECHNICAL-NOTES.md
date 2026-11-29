# Engineering note · Boundaries that made the release
## Data flow
User-enrolled local inbox → versioned text snapshot → project-scoped parsing and bounded local model advice → candidate, evidence receipt and review → downloadable Markdown brief. An original-line reference and byte hash make an extraction checkable. They do not prove a source is authoritative. “Potential disagreement” is a cue for research, not an adjudication or a status update.

Research and formal schedule are separate persistence paths. Always distinguish scope, source authenticity, exact bytes, current decision status, the user's permission and transaction eligibility. Only a separately authenticated synthetic lab can demonstrate authorized mutation in an isolated workspace. Ordinary research cannot promote its own origin or grant itself writes.

Emergency stop is a backend control. Persisted stop state and revoked work are coupled to process termination when inference is active. Queued work is isolated rather than quietly replayed. A restart leaves stopped state in place; clearing the workspace latch is not permission to start every project. Use the actual test and acceptance log, not the visual state, as evidence.

## Three experiments worth sharing
- **A signature does not make a proposal effective.** On the same 24 no-write cases, V6, V7 and V8 committed 11, 9 and 1 unintended changes respectively. The last failure accepted an incorrectly signed effective-status statement alongside a not-yet-final discussion. V12 therefore does not promote this path into real-project automation.
- **Finding a candidate is easier than proving the link.** A separate V18 1.5B retrieval trial matched 14/21 true pairs versus 4/21 for lexical comparison, but incorrectly linked 5/9 cases with no true counterpart. A stricter combination avoided such links while retaining only 1/21 true pairs. These are case counts on a finite held-out synthetic set, not a V12 feature or a deployment benchmark.
- **The actual V12 model contribution is bounded.** In one 28-document benchmark the model recommended HOLD for every item; V12 nevertheless preserved exact receipts in all 28 and did not write formal fields. Receipts and watcher results are product evidence; these counts do not establish general semantic accuracy. Later experimental architectures and private test assets are preserved separately and are not shipped.

## What remains open
Complex mixed-project document association, general language extraction, confirmation that a real decision is currently effective, public web/RSS operational reliability, and platforms beyond tested Linux x86_64. This note publishes only aggregate observations and the engineering conclusions. It contains no raw held-out records, private source data or evaluator fixtures.
