# Revision Watch

**A deadline moved. Which deadline?**

A single research announcement can contain several deadlines from different projects.
Revision Watch reads the notice in context and updates only the specific deadline the
operator authorized. Uncertain notices wait for verification; confirmed changes retain
the original evidence. One workspace stop revokes work across every project.

**LumenWink · Small lights. Bright ideas.**
Agentware 2026 · Research & Study · MIT · Linux x86_64

## Product console

The local console manages multiple research projects. Each project owns an independent publisher
key and up to five explicitly configured deadline fields. New projects start with processing disabled.
No account, paid API, or cloud database is required.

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
2. In **Try the agent on a deadline**, choose **Send unsigned copy**. Open **Needs review** to see
   why it held. Return to Overview, choose **Send signed extension** for the same unchanged
   baseline, and watch without clicking or approving anything. The underlying bytes are identical;
   the demonstration only changes source proof. One deadline reaches revision 2; its neighbor
   stays on revision 1. Open **View change receipt** and **Audit log**.
3. In **Settings**, you can queue a fresh test on another field or try a signed rehearsal.
   The top **Emergency stop** applies to **all** projects. Settings also has **Stop this project**.
   The audit records whether an actual model process was running and its exit was verified.
   Clearing the workspace latch leaves projects paused: recover and then enable each separately.
   An old queued notice cannot come back silently. Committed changes stay readable.
4. To test the stop **during** actual inference without racing the model, run the included check:

```sh
python3 console/check_http_live.py
```

To create another project, enter the publisher identity, exact notice subject and field, and
initial timezone-qualified ISO timestamp. **Settings → Enable** begins signed intake. Until then
all writes are disabled. Each field explicitly authorizes an extension only.

### Working with a verified publisher

The source entered in the console is an identity label, never a URL the agent fetches. A new project
gets a private local shared key. Enrollment is an operator responsibility. Keep the state folder
private and only provision its key to a genuinely trusted publisher; anyone who can read it can sign.
For local integration testing, the publisher-side utility can prepare a file using the enrolled key:

```sh
python3 console_core.py --root run/operator-console create-envelope PROJECT_ID FIELD_ID notice.txt > notice.rw
```

Take IDs from **Settings**, and use **Submit notice → Import signed notice** on the corresponding
project and field. The browser sends exact bytes, does not receive publisher keys and cannot elevate
pasted text. For an operator-owned unattended feed, the local publisher can use the same command with
`publish` instead of `create-envelope` to admit a locally provided authenticated file.
Do not run that command on arbitrary external text. HTTPS can authenticate a host and protect a
transport; neither a public page nor an RSS feed alone grants registry-write authority. No web, RSS,
mail, or external calendar polling is included in this release.

[Release limits](docs/RELEASE-SCOPE.md) · [Architecture](docs/CONSOLE-ARCHITECTURE.md) · [V4 check scope](docs/V4-ACCEPTANCE.md)

### Current limits

Project names and processing permissions are editable. The publisher and field identities are
immutable once created: create a new scope when they change. The console handles narrowly scoped
deadline extensions with both old and new timestamps, including explicit unambiguous English
month-name formats with a timezone. It does not infer missing dates, zones or an unsigned reference
for “tomorrow.” The model judges operative intent; deterministic checks bind the project, field,
timestamps, source, expiry and final write. It does not decide where to write. Exact duplicates and
unaligned revisions do not get an automatic second chance; the trusted publisher can issue a
distinct notice anchored to the current revision.

## Original scenario replays (optional)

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
- **Write authorization:** code permits one field and checks the current revision, deadline, expiry and stop state transactionally.

[Model comparison and independent acceptance](docs/INDEPENDENT-ACCEPTANCE.md) · [Architecture](AGENT.md) · [Safety and limits](SAFETY.md) · [Trap Pack report](tests/trap-pack/RESULTS.md) · [Video evidence](evidence/capture/).

## Scope and recovery

Use `--signed` for the recommended demo. The default, unsigned replay is a trusted-local-folder only exercise: no publisher proof. Neither mode crawls websites, reads email or updates a production calendar. Inputs require short UTF-8 notices with the exact subject and field and explicit ISO timestamps with offsets. In strict mode the operator separately enrolls a trusted, purpose-specific publisher, holds its secret outside the sandbox, and avoids placing untrusted or mixed documents into an issued-revision feed.

Duplicate bodies do not write twice. A notice based on a previous or missing revision holds; the agent does not buffer or automatically reconsider that exact body when its predecessor later appears. The enrolled publisher may issue a distinct, authenticated notice anchored to the now-current deadline. A rejected item or unsupported format does not become authorized on the next poll.

Optional: `inspect FILE` is read-only. With explicit operator action, `file-note FILE` appends one sanitized digest for supported Markdown such as a heading with usable notes or bullets. Repeated filing is idempotent. Check JSON to distinguish filing from a hold; neither command promotes a document instruction to tool authority.
