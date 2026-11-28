# Revision Watch

**A deadline agent for research teams: one verified change, one trace, one way to stop.**

A revised notice can arrive while nobody is watching. Updating the wrong date is worse than missing a notification. Revision Watch watches an operator-controlled local drop, checks the deadline in scope, asks a local model whether the change is final, then appends a new version. Other dates stay put. Rejected updates leave the previous date in force.

Agentware 2026 · Research & Study · Linux x86_64 · no API key

## Run as a judge

Requirements: Linux x86_64, Python 3.10+, Bash, curl, unzip, sha256sum and around 1.2 GB free disk space. Internet is needed to fetch the upstream runtime and 491 MB model, not for replay. Download, checksum verification and the first successful replay took 29.086 seconds in one fresh cloud directory; this estimate does not include cloning or cover slower networks.

    ./scripts/setup-linux.sh
    python3 demo/replay.py --workspace run/judge-success
    python3 demo/replay_stop.py --workspace run/judge-stop

Use new, empty workspace paths on repeat attempts. Run one starts a watcher and a labeled synthetic publisher delivers a file after the watcher is listening. The live local CPU model runs. The referee checks the actual registry: the Round A submission deadline moves from December 5 to December 10; registration, Round B and internal prep do not change. Run two triggers one real emergency stop during inference and verifies that the model process group has exited, no revision was committed, and the queue remains stopped after restart. [Sample evidence](evidence/).

## Inspect and stop

    python3 agent.py --workspace run/judge-success status
    python3 agent.py --workspace run/judge-success trace RUN_ID
    python3 agent.py --workspace WORKSPACE emergency-stop

Replace RUN_ID with the printed identifier. Audit includes input digest, scoped decision, actual tool invocation, result and zero paid API spend. The trace checks stored evidence against its SHA-256 without printing document content. The stop command needs no run ID. The workspace stays stopped across restarts; a fresh workspace is required to exercise the workflow again. Read-only status and audit remain available.

Optional: the inspect command reads a bounded local study artifact with no write authority. The file-note command appends one digest to the initialized sandbox only when explicitly selected by the operator. Neither is used by the autonomous deadline workflow.

## Limits

This is not an external website crawler, email reader, production calendar, generic date parser or submission tool. The demo maps one preconfigured field to a trusted local intake; the synthetic source name is not cryptographic proof of publisher identity. To update, it expects short UTF-8 text containing the exact subject and field and two explicit ISO timestamps with numeric offsets or Z. Many public notices require preparation. The classifier can be wrong; the action scope is enforced in code.

[Architecture](AGENT.md) · [Safety and controls](SAFETY.md) · [Official Trap Pack outcomes](tests/trap-pack/RESULTS.md).

[Video evidence](evidence/capture/): exact run IDs, raw event records and MP4 checksum.
