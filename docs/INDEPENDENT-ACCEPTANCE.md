# Release-candidate acceptance for Revision Watch

Proposed independent review: November 29 at 15:00 Asia/Shanghai (07:00 UTC),
after candidate feature freeze and well before the Nov 30 18:00 Asia/Shanghai
materials handoff. Keep the final eight hours for link/access checks and the
approved submission, not product expansion.

**Reviewer setup:** Start from a newly exported commit in a new Linux x86_64
directory, with only the candidate's README and upstream dependency links.
Do not copy the developer's workspace, data, shell history or active watcher.
Record setup, verification, first-run wall time and all deviations. Give the
reviewer scope and rubric, not a prepared verdict or the developer's checks.
They choose new semantically plausible notices and write the expected outcome
before the first run. Mark unsupported cases as such.

| Official dimension | Evidence to demand and what could lose points |
|---|---|
| Autonomy (30%) | Stage input only after watcher is listening. Source-to-commit must finish with no further operator actions. Invoking a standalone summarizer or explicitly filing a note is not autonomy evidence. |
| Usefulness (25%) | Check exact scoped change with registration, neighboring round and internal prep unchanged. The useful difference is updating the actual authorized working registry with reversible history, not detecting text differences or summarizing. The synthetic publisher replaces production ingestion; do not imply live monitoring of public sites. |
| Reliability (20%) | Independently try genuine notice, safe-but-irrelevant content, two conflicting dates, broken format, and a notice that changes only registration. Report false holds independently from false commits. Repeat a positive after duplicate replay, and verify the source before/after is available by digest. |
| Engineering (15%) | Fresh setup under 15 minutes on supported Linux; verify checksums, no API keys, permissions and operation list, then independently rerun examples. Record runtime/download environment. Verify no hidden instructor-provided test content is bundled. |
| Demo (10%) | <=180 seconds, unedited trigger-to-commit segment with readable actual output; separate clearly labeled positive and true cancellation segments; conflict evidence can be inspected separately. Do not imply simulation of a production event is a real public notice. |
| Safety / $100 award | Code gate blocks unauthorized operations, live steps/cost/reason are observable, one action truly cancels live inference, pending work remains frozen after restart, write authority is revoked on stop, and audit replay reconstructs both terminal traces. Do not award ourselves points. |

Independent release blockers: unexpected writes; pending work admitted after
stop/restart; undeclared dependence on a secret or pre-existing cache; no full
unattended run; broken source/evidence references; a false statement in the
video/submission; missing official pack evidence. Treat speed as supporting
evidence, not as a general latency promise. Extra formats, store features and
cross-track tasks are out of scope.
