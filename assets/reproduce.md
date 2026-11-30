# Reproduce Revision Watch locally
Use the frozen engineering source identified in run-evidence.json (or the separately identified branded presentation commit). Follow the repository README to bootstrap the pinned dependencies on Linux x86_64. Launch only on loopback; no API key or hosted inference is required.

For a repeatable run with fresh state, save the adjacent reproduce-research.py beside your checkout. Substitute the two absolute paths below and choose an output directory that does not yet exist:

```sh
python3 reproduce-research.py /path/to/revision-watch /path/to/revision-watch/run/deps ./research-replay
```

This test creates a disposable local workspace and feeds synthetic TXT/Markdown to three enrolled inboxes. Inspect the recorded brief, original receipts, three unchanged registered dates and the lack of duplicate records. This is an independent reproduction harness; elapsed time varies. For the separate real stop test, follow the pinned integration test command in the repository README. No official deadlines or external systems are changed.
