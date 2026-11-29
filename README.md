# Revision Watch

**A deadline moved. Which deadline?**

One call for papers can contain a submission cutoff, a registration date and a workshop extension. Revision Watch keeps **one preauthorized submission deadline** current, even when nobody is watching. It reads context to decide whether a proposed change is operative, then records the old value, the new value and the source. Neighboring dates stay put.

Agentware 2026 · Research & Study · Linux x86_64 · no account or paid API

## Run as a judge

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
