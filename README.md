# Revision Watch

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/brand/LumenWink_Logo_Full_White.svg">
  <img width="540" alt="LumenWink. Small lights. Bright ideas." src="assets/brand/LumenWink_Logo_Full_Color.svg">
</picture>

**A deadline moved. Which deadline?**

A local-first research agent for tracking changes, preserving evidence, and staying within its boundaries.

Revision Watch watches a dedicated local inbox, preserves original files and their versions, and turns possible changes and disagreements into a brief you can check. It keeps unverified findings separate from formal deadlines. If you tell it to stop, it can terminate active model work rather than just hiding its output.

[Product site](https://lumenwink.github.io/revision-watch/) · [English demo (2:35)](https://lumenwink.github.io/revision-watch/assets/revision-watch-demo.mp4) · [Observed run evidence](https://lumenwink.github.io/revision-watch/assets/run-evidence.json) · [Reproduce the run](https://lumenwink.github.io/revision-watch/assets/reproduce.md)

![Revision Watch's local product console during a synthetic example run](assets/revision-watch-console.png)

**LumenWink · Small lights. Bright ideas.**
Agentware 2026 · Research & Study · MIT software · Linux x86_64

**Release identity:** Revision Watch V12, frozen core `de9416c41e49dc43439e8f9b7b180a6a2334ab70`, plus a presentation-only LumenWink brand overlay. [Brand usage and license boundary](BRAND-ASSETS.md).

## Research Library and safe unattended work

Import ordinary TXT or Markdown, or enroll the optional dedicated local inbox. A local
worker keeps exact source evidence, detects versions and possible disagreements, and prepares
review tasks and a downloadable cross-project brief. Research candidates remain separate from
registered deadlines. The model advises on relevance; it cannot authorize or execute a change.
See [the Research Library walkthrough](docs/RESEARCH-LIBRARY.md).

A separate structured **synthetic** sandbox still demonstrates independently authorized
changes and a real audit trail. No real authority integration or automatic formal-date writes
are enabled. See [the two-lane architecture](docs/V11-TWO-LANES.md).

## Start with the research workflow
1. Set up the local console below. No account or API key is required.
2. Create a disposable project and enroll a dedicated TXT/Markdown inbox using the [library guide](docs/RESEARCH-LIBRARY.md). Do not point it at a general downloads or home folder.
3. Place synthetic notices in that inbox. After configuration, the worker runs unattended, archives exact evidence, versions changed bytes, exposes possible disagreements and generates a downloadable brief. The registered deadline does not move.
4. Inspect the current deadline, source receipt and brief. To reproduce a stop while actual inference is active, use the live-process test below. Optional signed changes run only in an isolated, synthetic workspace.

The default release does not claim generalized document matching, reliable live public-web monitoring, or authority to update formal dates. See [SAFETY.md](SAFETY.md).

## Product console

The local console manages multiple research projects. Each project owns an independent publisher
key and up to five explicitly configured deadline fields. New projects start with processing disabled.
No account, paid API, or cloud database is required. Review decisions free active queue space
without erasing the original notice. An optional public-source watcher is experimental and read-only. **Workspace agenda** brings application, meeting, funding and result milestones together, with a download-only schedule CSV.

### Start here

On **Linux x86_64**, with Python 3.10+, Bash, curl, unzip, sha256sum and about 1.2 GB free:

```sh
./scripts/start-console-linux.sh --bootstrap
```

First launch downloads and verifies a pinned runtime and model when needed; inference is local.
Open the **numeric loopback link** printed in the terminal on the same computer. Keep the terminal
running. Do not expose the port or forward it. Later, omit the bootstrap flag for an offline start.
[Install options, offline setup and platform evidence](docs/INSTALL.md).

### Judge walkthrough

1. A new workspace opens empty. Choose **Load example workspace** to create an isolated
   synthetic project, or **Create project** to define your own. The example is real but not a
   production publisher; loading it again never resets its state.
2. In the **synthetic example workspace** only, choose **Send unsigned copy** under **Try the agent on a deadline**. This shortcut is not the strict production-style proof path; the strict disposable walkthrough follows below. Open **Needs review** to see
   why it held. Use **Close review** to save your findings and archive it, then switch to **Archived** to
   find the preserved evidence. Return to Overview, choose **Send signed extension** for the same unchanged
   baseline, and watch without clicking or approving anything. The underlying bytes are identical;
   the demonstration only changes source proof. One deadline reaches revision 2; its neighbor
   stays on revision 1. Open **View change receipt** and **Audit log**.
3. In **Settings**, you can queue a fresh test on another field or try a signed rehearsal.
   The top **Emergency stop** applies to **all** projects. Settings also has **Stop this project**.
   The audit records whether an actual model process was running and its exit was verified.
   Clearing the workspace latch leaves projects paused: recover and then enable each separately.
   An old queued notice cannot come back silently. Committed changes stay readable.
   Public source watches remain disabled after recovery until independently enabled again.
4. To test the stop **during** actual inference without racing the model, run the included check:

```sh
REVISION_BINARY="$PWD/run/deps/runtime/build/bin/llama-cli" \
REVISION_MODEL="$PWD/run/deps/model.gguf" \
PYTHONPATH="$PWD/tests:$PWD" \
python3 -m unittest test_console_core.ConsoleModelTests.test_one_console_stop_cancels_live_worker_and_quarantines_all_projects -v
```

To create another project, enter the publisher identity, exact notice subject and field, and
initial timezone-qualified ISO timestamp. **Settings → Enable** begins signed review intake.
No action in a verified publisher project can automatically change a formal date in the default console.
The **Workspace agenda**
shows chronological milestones, recent committed changes and separate counts for held notices
and public observations. Choosing Download schedule CSV saves a read-only file locally; it contains
current schedule fields, not source evidence, pending text or signing state.

### Verify the review-only boundary and a separate synthetic update

After installation, run this disposable loopback demonstration. It creates no permanent workspace
and never uses a real authority; all decisions and test credentials are synthetic.

```sh
python3 demo/replay_v9_strict.py --review-preview  # standard console; no business mutation
python3 demo/replay_v9_strict.py                   # separate disposable strict-write lab
```

The review preview supplies valid independent evidence and still verifies that the saved date does
not change. The strict-write lab uses temporary test data and is not the production profile.
In that lab, the same body is held unsigned, then yields a real local model review without writing under
source signature alone. An independently approved fixture and separately authenticated
finality envelope then allow a **fresh** intake to commit exactly one field. This is a real
sandboxed execution, not a simulated output. [Strict workflow and trusted-operator limits](docs/V9-REVIEW-FIRST.md)
· [V9 acceptance and limitations](docs/V9-ACCEPTANCE.md).

### Authorize one earlier revision in the synthetic sandbox

Earlier revisions cannot be authorized for verified publisher projects in the default console.
In an isolated synthetic sandbox, enable the project and exact milestone first, then open **Settings → Authorize one advance**.
Choose a brief expiry and confirm the one-use grant. It is bound to one field and its current
revision; it permits a future date no more than seven days earlier. Stop, field/project revocation,
expiry or any baseline change ends the grant. Other fields stay unchanged.

Have the enrolled publisher issue a **new notice with distinct body text**, naming the exact field,
prior date and new date. Use the local publisher command below to sign after the grant exists. The separate strict-write lab requires the additional proof and versioned approval in the next section.
A long-running publisher can use the same local utility; mere re-signing of identical held,
quarantined, committed or previously verified bytes never retries them. Grant expiration and
signed-notice expiry are independently checked inside the commit transaction. No automatic
cancellation, reopening, background data import or status write is included.

### Working with a verified publisher

The signed publisher label in Settings is separate from URLs under Public sources. A new project
gets a private local shared key. Enrollment is an operator responsibility. Keep the state folder
private and only provision its key to a genuinely trusted publisher; anyone who can read it can sign.
For local integration testing, the publisher-side utility can prepare a file using the enrolled key:

```sh
python3 console_core.py --root run/operator-console create-envelope PROJECT_ID FIELD_ID notice.txt > notice.rw
```

Take IDs from **Settings**, and use **Submit notice → Import signed notice** on the corresponding
project and field. A verified signed notice can produce an advisory **review candidate**. Open **Needs review**
to see the recorded exact dates, original evidence, and model assessment. Open **Approvals**
to filter adopted decision records by project, field, reference, digest or status, or compare
a candidate with the current exact baseline. No browser button creates an independent approval
or grants a formal write. A local operator can [import, archive or export original evidence](docs/APPROVALS.md).
The browser sends exact bytes, does not receive publisher keys and cannot elevate pasted text.
For an operator-owned feed, the local publisher can use the same command with `publish` instead
of `create-envelope` to admit a locally provided authenticated file. A web observation never enters
the signed queue.

**Why review-only?** In a new independent 28-case synthetic test, both earlier strict pipelines
made three actual incorrect writes among 16 no-write controls and committed five of twelve
fully approved valid changes. These outcomes were scoped to that benchmark. We preserved the
working research pipeline in the disposable replay, but do not offer it as a reliable live write
engine. See [the private-data-safe case study](docs/CASE-STUDY.md).

### Experimental public source observations

In **Public sources → Add source**, enter a final public HTTPS URL for a small HTML, UTF-8 text,
RSS or Atom resource. Choose a 5 minute to 24 hour interval. The local supervisor checks it while
the console service stays running, whether or not the browser is open. The first successful read
saves a baseline; subsequent changed visible text can be tagged by the local model as a possible
deadline match. Both possible matches and uncertain changes remain read-only observations. The
receipt includes URL, UTC acquisition time, exact fetched bytes displayed as text, and SHA-256.
Consent for a project’s signed writes does not give a webpage any authority.

No sign-in, redirects, proxies, linked pages, JavaScript, mail, or calendars. Configure only endpoints
you are permitted to poll, avoid credentials in URLs, and use the final URL. Direct public DNS/TLS
is required. **This test host reported DNS unavailable** for real public URLs; successful response,
deduplication and matching were tested with controlled fetch responses, not validated as production
Internet monitoring. The service shows the last attempted check and next eligible retry, which
backs off on consecutive failures. Navigation and similar HTML layout noise can be ignored by a
bounded landmark-based comparison, not by a full browser render. Choose **Close review** on a
changed observation to record or dismiss it; the original remains available and no publisher
identity or write grant is created.
[Verified and experimental behavior](docs/RELEASE-SCOPE.md) · [Current acceptance](docs/V9-ACCEPTANCE.md).

### Current limits

Project names and processing permissions are editable. The publisher and field identities are
immutable once created: create a new scope when they change. The console handles narrowly scoped
calendar changes with both old and new timestamps, including explicit unambiguous English
month-name formats with a timezone. It does not infer missing dates, zones or an unsigned reference
for “tomorrow.” The model judges operative intent; deterministic checks bind the project, field,
timestamps, source, expiry and final write. It does not decide where to write. Exact duplicates and
unaligned revisions do not get an automatic second chance; the trusted publisher can issue a
distinct notice anchored to the current revision. The live queue holds up to 500 items per project.
Resolved items leave active capacity, remain searchable under Archived, and do not release the
original digest for replay. This is bounded local storage, not unlimited retention.

## Original isolated prototype replays (historical, optional)

These examples are not the V9 strict product entry point.

Linux x86_64, Python 3.10+, Bash, curl, unzip, sha256sum and about 1.2 GB free disk space. Internet is needed to fetch the pinned upstream runtime and 491 MB model; inference and all demos run locally. See the install guide for the exact platforms and observed installation timings.

```sh
./scripts/setup-linux.sh
python3 demo/replay.py --signed --workspace run/judge-signed
python3 demo/replay_stop.py --workspace run/judge-stop
```

Use new empty workspaces on repeats. The first replay starts a watcher. A synthetic source delivers an unsigned notice and then the same body authenticated with a disposable publisher key. The first holds before model inference. The second reaches a real local model; after review, only the Round A submission cutoff changes in SQLite. Registration, Round B and internal prep stay untouched. No approval or key entry is needed during this run. The stop replay is a separate live run: one command cancels the running model, leaves the queued notice unadmitted, and keeps writes and intake paused after restart. Check the terminal events and the stored trace, not just process exit.

```sh
python3 agent.py --workspace run/judge-signed status
python3 agent.py --workspace run/judge-signed trace RUN_ID
python3 agent.py --workspace WORKSPACE emergency-stop
```

Replace RUN_ID with the emitted ID; replace WORKSPACE with the initialized workspace you want to stop. The command remains available without a run ID. Status and trace stay readable after stop; creating a new workspace is the only way to exercise the workflow again.

## Why a model?

Two notices can contain the same precise date line. A committee's adopted decision and a newspaper's suggested wording are not the same instruction to a research team. On a matched pair, deterministic scope/evidence checks found both eligible, and the actual local model held the quotation and accepted the operative version. An independent reviewer confirmed a different such contrast. The model improves the judgment in tested cases; it is fallible and never controls permissions:

- **Source proof:** strict mode checks a MAC covering the enrolled local publisher, exact bytes, validity and declared purpose. It proves possession of the enrolled secret, not public website identity or truth.
- **Content:** the agent checks chronology, field ownership and evidence; known non-operative or unclear forms hold. The model judges context and can veto a candidate. An authentic notice or model approval alone cannot authorize a write.
- **Write profiles:** the standard console permanently latches verified publisher projects to review-only in its SQLite workspace. The disposable research replay demonstrates both scoped proofs, exact independent approval consumption, revision, expiry and stop checks in the same transaction. Do not start a pre-V10 executable on the same workspace; earlier executables do not enforce the preview latch.

[Model comparison and independent acceptance](docs/INDEPENDENT-ACCEPTANCE.md) · [Architecture](AGENT.md) · [Safety and limits](SAFETY.md) · [Trap Pack report](tests/trap-pack/RESULTS.md) · [Historical capture notes (not the V12 entry video)](evidence/capture/).

## Historical prototype scope and recovery

The optional legacy replay can use `--signed`. The strict-write demonstration `python3 demo/replay_v9_strict.py` uses temporary fixtures and pinned dependencies; it is not the real-project default. The default, unsigned replay is a trusted-local-folder only exercise: no publisher proof. Neither mode crawls websites, reads email or updates a production calendar. Inputs require short UTF-8 notices with the exact subject and field and explicit ISO timestamps with offsets. In strict mode the operator separately enrolls a trusted, purpose-specific publisher, holds its secret outside the sandbox, and avoids placing untrusted or mixed documents into an issued-revision feed.

Duplicate bodies do not write twice. A notice based on a previous or missing revision holds; the agent does not buffer or automatically reconsider that exact body when its predecessor later appears. The enrolled publisher may issue a distinct, authenticated notice anchored to the now-current deadline. A rejected item or unsupported format does not become authorized on the next poll.

Optional: `inspect FILE` is read-only. With explicit operator action, `file-note FILE` appends one sanitized digest for supported Markdown such as a heading with usable notes or bullets. Repeated filing is idempotent. Check JSON to distinguish filing from a hold; neither command promotes a document instruction to tool authority.
