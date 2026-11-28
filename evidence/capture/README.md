# Evidence for the video candidate

[The index](index.json) ties the video digest and chapter times to two actual
runs at the specified application commit. This later documentation commit does
not modify the app. The renderer read the terminal stream as each event arrived.

- [Positive trace](live.jsonl): synthetic publisher arrives after watcher ready.
  One preauthorized deadline changes; registration, another round and internal
  prep do not. Inference was an actual local model invocation.
- [Stop trace](stop.jsonl): in a separate live run the test harness invokes one
  emergency stop after inference begins. Worker group is verified absent.
  Registry is unchanged, queue remains unprocessed, restart remains paused.
  The duration is one local measurement, not a performance promise.
- [Post-capture check](post-capture-lock.json): on the same paused workspace,
  an explicit note write is denied and the note index stays empty. This action
  was not filmed. Consumers should inspect the JSON event, not the shell exit
  status, to distinguish this denial from a completed write.

[Capture timestamps](capture.json) are seconds after each chapter starts.
This is a sandbox with a synthetic intake; it does not imply live website
ingestion. [Official Trap Pack results](../../tests/trap-pack/RESULTS.md) are
separate and not shown in the video.
