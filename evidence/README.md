# Recorded executions

These JSONL files were captured by running the corresponding replay commands
in fresh application workspaces with the actual pinned CPU model. Each file is
a separate sample, not an aggregate and not a video mockup.

- [Positive replay](verified-positive.jsonl): a synthetic publisher delivers
  one notice. The trace contains the actual local model start/verdict and one
  on-disk revision. A final independent registry read verifies three records
  did not move.
- [Stop replay](verified-stop.jsonl): model started, second notice queued,
  workspace stop accepted, actual process SIGKILL exit observed, and the next
  watcher invocation remains paused. The final registry matches the initial
  registry. The latency is accepted-to-verified-exit in this single replay.

The application source used for these traces already included the local note
filing and global stop controls. The official case summaries are under
[tests/trap-pack](../tests/trap-pack/RESULTS.md), and were measured separately.
