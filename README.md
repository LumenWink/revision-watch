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
No account, paid API, or cloud database is required. Setup requires Linux x86_64, Python 3.10+, Bash, curl, unzip, sha256sum and about 1.2 GB free disk space.
The one-time fetch downloads a pinned runtime and model; inference stays local. The terminal is needed to launch the service;
project setup, intake, permission changes, review, audit and emergency stop are in the browser.

```sh
./scripts/setup-linux.sh
./scripts/start-console-linux.sh
```

Open the **numeric `http://127.0.0.1:PORT/`** link printed in the terminal on the same computer.
Keep the terminal running; do not expose this port or pass it through a proxy. The sample project,
**Fellowship deadline lab**, is visibly labeled as a synthetic sandbox. It uses the same real model,
database, and emergency-stop path as other projects.

1. Open **Fellowship deadline lab → Settings → Sandbox publisher**. Choose one deadline and
   **Unsigned extension**; queue it and look in **Needs review**. No deadline changes.
2. Choose **Issued extension** on the same field. After the worker finishes, **Overview** shows
   one committed revision, an evidence line, digest and trace. A neighboring deadline stays at
   revision 1. Use **Audit log** to see source admission, scope checks and the model's verdict.
3. Use **New project** (the plus in Projects). Choose a sandbox for a disposable, fully browser-based
   trial, or a verified publisher for a real workflow. Add your own notice subject, exact field
   name and timezone-qualified ISO start date. Subjects and field names use ASCII letters, numbers,
   spaces and hyphens. **Settings → Enable** starts processing.
4. Queue a fresh signed test, then click **Emergency stop** in the top bar while the worker is
   processing. This stops **all** projects, not only the selected one. Settings also has a project-only
   stop. Audit distinguishes a verified worker exit from a stop when there was no live worker.
   Queued notices are quarantined; they never replay silently. Clearing the workspace stop
   does not restart anything: explicitly recover a project, then enable its fresh intake.
   Prior committed revisions are retained.

For a repeatable browser-independent test of a stop **during actual inference** (it waits for
`model_started` rather than relying on human timing):

```sh
python3 console/check_http_live.py
```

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

[Product acceptance and reproducible checks](docs/V3-ACCEPTANCE.md)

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

Linux x86_64, Python 3.10+, Bash, curl, unzip, sha256sum and about 1.2 GB free disk space. Internet is needed to fetch the pinned upstream runtime and 491 MB model; inference and all demos run locally. One independent cold download and checksum run took 27.267 seconds on a cloud test host. This excludes cloning and does not predict other networks.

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
