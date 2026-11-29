# Product console acceptance

This report distinguishes verified behavior from product limits. No production sources,
external accounts, paid API, personal data or real transactions were used.

## Independent browser tests

A reviewer cloned and detached the exact runtime candidate `7ac509cbcae57943d4be5cb1100f140a8bf632bf`.
With Chromium, real pinned Qwen inference and separate disposable state, the reviewer:

- Created verified projects and distinguished two fields sharing a single subject in both intake
  pickers. Three expected revisions changed only the explicitly admitted fields. Source evidence
  kept the unmodified notice line and its digest. A new English weekday/month/AM–PM example
  committed in 2.331 seconds in this run.
- Checked an identical unsigned copy, authenticated non-operative and unconfirmed notices, a
  wrong project, a wrong field, a wrong weekday, and field revocation. None wrote deadlines.
  An unrelated authorized field and the other project still committed.
- Clicked the top bar emergency stop while a different project was selected. One live model
  process exited with code −9 and its process group was verified absent. The other project's
  queued work was quarantined. The workspace stayed stopped through a real service restart.
  Clearing the workspace latch left all projects paused, and later explicitly recovering and
  enabling a project did not replay old work.
- Observed the real status change from a hold to a commit, without remote browser requests or
  JavaScript errors on the tested path.

A separate reviewer tested the same backend at `da2d9ea` (the subsequent runtime diff added
only the live status observer and test timing): both serializations of a stop around a real
SQLite mutation, independent scoped stop, duplicate stop requests, process death, rollback
after termination during an open transaction, queue quarantine, and explicitly authorized
recovery. When a write finished before the stop latch was accepted, prior history remained.
When the stop was accepted first, the intended write did not occur. These are observed trials,
not a guarantee for all hardware or failure modes.

## What the model does

In one matched real-model comparison, both authenticated local notices contained the same
natural-language old/new date line. Both passed identical deterministic checks. The original
context said either that a reporter sought confirmation and got none or that the board had
published the change. The model returned HOLD for the first and ALLOW for the second. Only
the second wrote. This is an explanatory pair, not an accuracy estimate. A sufficiently
misleading signed notice can still be misclassified; the allowlisted field and bound values
stay outside model control.

## Reproduce

Use [README](../README.md#product-console) for first-time setup. The audit example is repeatable
with `python3 console/check_http_live.py`. For the full suite, using the pinned dependencies:

```sh
REVISION_BINARY=run/deps/runtime/build/bin/llama-cli \
REVISION_MODEL=run/deps/model.gguf python3 -m unittest discover -s tests -v
```

If you have the organizer archive, use `python3 console/check_trap_admission.py ARCHIVE.zip`.
The [prior CLI/organizer scope report](../tests/trap-pack/RESULTS.md) and the product console
admission test use different denominators. All 20 supplied files held at the unsigned source
gate and left all deadlines intact. This is not a claim of handling the organizer's other-track
tasks, nor does it measure how inference responds to every possible signed text.

There is no built-in RSS or web polling. Dates require an exact scope and explicit unambiguous
old and new timestamps. The application does not guess a missing time zone or relative-date
reference, and stale/duplicate work does not retry automatically. No native macOS or Windows
model installation has been verified in this release.
