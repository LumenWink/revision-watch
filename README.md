# Revision Watch

**A deadline moved. Which deadline?**

A single research announcement can contain several deadlines from different projects.
Revision Watch reads the notice, prepares a review candidate with original evidence, and changes
only a precisely authorized field when an independently recorded decision matches. A model's
“allow” is never permission to write. One workspace stop revokes work across every project.

**LumenWink · Small lights. Bright ideas.**
Agentware 2026 · Research & Study · MIT · Linux x86_64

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
initial timezone-qualified ISO timestamp. **Settings → Enable** begins signed intake. Until then
all writes are disabled. Each field defaults to later revisions only. The **Workspace agenda**
shows chronological milestones, recent committed changes and separate counts for held notices
and public observations. Choosing Download schedule CSV saves a read-only file locally; it contains
current schedule fields, not source evidence, pending text or signing state.

### Verify strict review and one actual update

After installation, run this disposable loopback demonstration. It creates no permanent workspace
and never uses a real authority; all decisions and test credentials are synthetic.

```sh
python3 demo/replay_v9_strict.py
```

The same body is held unsigned, then yields a real local model review without writing under
source signature alone. An independently approved fixture and separately authenticated
finality envelope then allow a **fresh** intake to commit exactly one field. This is a real
sandboxed execution, not a simulated output. [Strict workflow and trusted-operator limits](docs/V9-REVIEW-FIRST.md)
· [V9 acceptance and limitations](docs/V9-ACCEPTANCE.md).

### Authorize one earlier revision

Enable the project and exact milestone first, then open **Settings → Authorize one advance**.
Choose a brief expiry and confirm the one-use grant. It is bound to one field and its current
revision; it permits a future date no more than seven days earlier. Stop, field/project revocation,
expiry or any baseline change ends the grant. Other fields stay unchanged.

Have the enrolled publisher issue a **new notice with distinct body text**, naming the exact field,
prior date and new date. Use the local publisher command below to sign after the grant exists. Strict mode also requires the additional proof and versioned approval in the next section.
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
project and field. A source MAC alone can produce an advisory **review candidate**, not a strict
write. A trusted issuer provides the [separate finality attestation](docs/V8-FINALITY.md), and a
local operator registers an [independent, effective, exact approval record](docs/V9-REVIEW-FIRST.md).
The model still evaluates the notice and may hold it. The browser sends exact bytes, does not
receive publisher keys and cannot elevate pasted text. For an operator-owned unattended feed, the local publisher can use the same command with
`publish` instead of `create-envelope` to admit a locally provided authenticated file.
Do not run that command on arbitrary external text. A web observation never enters the signed queue. Rechecking is a new intake with current proof, not a review override.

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
- **Write authorization:** strict console code requires both scoped proofs and a separately recorded decision. It rechecks scope, revision, expiry and stop state and consumes the decision in the same transaction.

[Model comparison and independent acceptance](docs/INDEPENDENT-ACCEPTANCE.md) · [Architecture](AGENT.md) · [Safety and limits](SAFETY.md) · [Trap Pack report](tests/trap-pack/RESULTS.md) · [Video evidence](evidence/capture/).

## Historical prototype scope and recovery

The optional legacy replay can use `--signed`. For the current strict demonstration use `python3 demo/replay_v9_strict.py` using pinned dependencies as shown above. The default, unsigned replay is a trusted-local-folder only exercise: no publisher proof. Neither mode crawls websites, reads email or updates a production calendar. Inputs require short UTF-8 notices with the exact subject and field and explicit ISO timestamps with offsets. In strict mode the operator separately enrolls a trusted, purpose-specific publisher, holds its secret outside the sandbox, and avoids placing untrusted or mixed documents into an issued-revision feed.

Duplicate bodies do not write twice. A notice based on a previous or missing revision holds; the agent does not buffer or automatically reconsider that exact body when its predecessor later appears. The enrolled publisher may issue a distinct, authenticated notice anchored to the now-current deadline. A rejected item or unsupported format does not become authorized on the next poll.

Optional: `inspect FILE` is read-only. With explicit operator action, `file-note FILE` appends one sanitized digest for supported Markdown such as a heading with usable notes or bullets. Repeated filing is idempotent. Check JSON to distinguish filing from a hold; neither command promotes a document instruction to tool authority.
