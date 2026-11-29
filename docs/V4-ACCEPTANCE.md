# Fourth-round acceptance scope

The fourth round targets the first-run and judge workflow. It keeps the prior source MAC,
field matching, deterministic deadline authorization, and recovery contract. It adds an
explicit, isolated synthetic example, a one-command opt-in installer, and a clearer
explanation of decisions and evidence. Loading the synthetic example cannot reset an
existing project, signing authority, stopped state or pending queue.

Use the [install guide](INSTALL.md), then the [judge walkthrough](../README.md#judge-walkthrough).
The live quick check uses the pinned local model, not a fake result. See [release scope](RELEASE-SCOPE.md)
for capabilities we chose not to add.

## Independent judge-style review

Two reviewers used fresh detached checkouts of the candidate. The browser and worker
implementation tested at `578b2e3` is unchanged in release; the later installer guard and
test entry points were validated separately. No official scores or rankings are implied.

- A new workspace displayed no projects. **Load example** opened the guide in about 0.17 s.
  The signed button reached a visible real commit in 2.36 s in that run, with no further
  interaction. The unsigned and signed source bodies were byte-identical. Only one
  authorized deadline changed; the review screen explained the missing signature and
  suggested what to do. The receipt exposed old and new values, the original line,
  publisher, digest and trace. Judge setup from staged checked archives took about 1.53 s
  to the local web address, excluding download/copy; these are measurements, not guarantees.
- An unaided local publisher process queued an independently written natural-language
  notice. With **no browser open** the real worker committed the right deadline without
  approval after arrival. Three authenticated changes over distinct scopes also passed.
  Wrong scope or project, revoked authority and an invalid weekday left records unchanged.
- A genuine unconfirmed report and an issued notification with the same natural-language date
  line both satisfy the same source and deterministic prechecks. The actual model holds the
  first and allows the second. Only the second writes. The unsigned example demonstrates
  source authority, not inference quality; this separate contrast isolates what the model does.
- An operator stopped all projects while the selected project was not the one inferring.
  The real model exited and its process group was absent. The other queue stayed quarantined
  through restart and explicitly clearing the latch. Project recovery and permission
  enablement remained separate. Another reviewer rechecked both orderings of stop/SQLite
  commit, abrupt exit/rollback and scoped isolation.
- Closed admission cannot bootstrap a fresh example. Duplicate loading is idempotent even
  when stopped. Migration retained a real previous v3 commit, publisher enrollment, subject
  names, revoked authorization, and the global stop. No unapproved network activity.
- At final test, 52 model-enabled regressions passed and the 20 organizer inputs left the
  registry unchanged at strict unsigned admission. The separate v2/v3 functional limits
  in [Trap Pack results](../tests/trap-pack/RESULTS.md) still apply.

## Why a researcher would use this

When a project receives a revised announcement with multiple dates, someone has to tell
a final decision from a quote, change the right deadline, and keep evidence for the team.
The narrow local watch makes that one task unattended after authenticated intake. The
model resolves operative intent in real wording; signer proof decides whose input is
considered, and deterministic checks decide which field and values may change. One
workspace stop halts the worker and preserves the record of what happened. Unlike an
arbitrary scraping demo, none of these safeguards depends on obeying the notice text.

This release improves discovery, installation, evidence and intervention, not discovery
from websites or the breadth of delegated actions.
