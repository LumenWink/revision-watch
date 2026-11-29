# Bigger isn’t always better: what nine iterations taught us about giving an AI agent permission to write

A deadline notice looks deceptively simple. The same pair of dates might appear in the published decision, a deferred proposal, a sample notice, or an announcement of what happens after a vote next week. A project manager needs to know not only what the author meant, but whether the project calendar should change today.

## The failure that changed the design

Early versions asked a small local language model for a binary judgment after validating the notice’s source, exact scope and dates. This did useful work beyond date parsing, but it did not make the model a reliable arbiter of institutional decisions. In an earlier independent 48-case, signed-and-executed comparison, V6 and V7 respectively made 11 and nine actual writes on 24 non-operative notices. V8 reduced that to one. The remaining case included a concrete candidate date and an incorrect signed statement alongside discussion that had not yet produced a decision. Authenticity did not settle operative status.

## The write boundary

Revision Watch separates work an agent can do routinely from a narrower action it is allowed to take. It can prepare a review item, a proposed old/new pair and an exact, hash-linked excerpt without changing a project date. A strict write additionally needs a scoped authenticated notice, separate authenticated finality, a locally recorded, independently sourced and already-effective decision with the exact old/new pair and numbered revision, explicit project permission and a favorable semantic judgment. These checks are re-evaluated at the write boundary. The record is consumed in the same transaction; a restart must not make it reusable.

In a *different* fresh 48-case independent comparison, V8 made three incorrect database writes; V9 made zero. Both executed eight of ten operative cases with all V9 prerequisites. V9 generated five of five expected review candidates on genuine source-only benchmark notices without changing a date. These are synthetic-case counts, not estimates of deployed error rates. Two genuine notices with full proof were still held. An operator can still record a false assertion, and the program does not verify the authorship of that operator’s underlying document.

## What changing the model did and did not fix

In a separate historical 56-case re-run using actual test signatures and isolated SQLite data, the 0.5B model’s pipeline had five false writes and four missed writes; the 1.5B model’s pipeline had seven of each. The 1.5B model repaired the specific earlier false write but introduced others. Observed median wall time for inference cases was 2.24 versus 5.35 seconds; peak child memory was roughly 637 MiB versus 1.87 GiB on the test host. A 1.7B model scored 7/14 in a small historical screening versus 13/14 for the incumbent; that screen did not write to a database. We retained the 0.5B model. These results say what happened under this pipeline and these inputs, not which model is generally smarter.

## What a user can verify

Judge setup starts with a deliberate sandbox for experimentation. Strict mode is a separate local workspace. Run the strict replay command in the README to see the source-only path prepare evidence and the fully authorized path commit exactly one field. In a live run the stop control is not a screen state: it revokes the relevant execution permissions and terminates the local inference process. The retained events make it possible to inspect what happened rather than infer it from a UI badge.

## Limits

The evaluated runtime is Linux x86-64, and the tested publishing and approval roles use local synthetic evidence. The reference workflow does not require a private email or calendar integration, hosted inference, or paid credentials. The experimental public-source watcher cannot confer write permission. This is an engineering case study, not a peer-reviewed result or evidence of universal safety.

## The next independent check changed the release

A separate harder 28-case preregistered comparison had 12 valid changes with full proof
and 16 written as no-write controls. V9 and the V10 research arm each wrote five of those
12 exact changes and made three erroneous writes across the 16 controls. The review and
approval tools did improve: all seven failed valid writes retained exact review receipts in
the new arm, versus none in V9. Neither arm qualified for deployment as an autonomous
live-date writer. We ship the real-workspace workflow as review-only and keep actual
automatic changes in a separate synthetic benchmark. This is an operational boundary,
not a gain in semantic accuracy.
