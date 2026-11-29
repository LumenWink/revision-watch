# Product console evidence

These are selected sanitized results from disposable local workspaces. No source keys,
registries, raw organizer fixtures or production inputs are included.

- `demo-run.json`: trace anchors for the filmed real local browser run. The task that commits
  and the in-flight task that is stopped have different traces. The stop measurement is one
  observed run, not a latency guarantee. The browser does not touch anything during the
  documented trigger-to-commit interval.
- `semantic-pair.json`: two signed notices with the same exact scoped date line, both eligible
  for review, one held by and one accepted by the actual model. Original language remains available
  for this synthetic example. These two cases are not an accuracy sample.
- `independent-global-stop.jsonl` and `independent-lifecycle.jsonl`: independent checks of the
  workspace/scoped stop, both commit orderings, queue behavior and restart. They used the
  exact same backend as the filmed runtime.
- `trap-admission.json`: 20 official archive fixtures, held before model or registry work.
- `full-regression.log`: 48 passing tests with real configured model. A previous parallel
  run hit a six-second test observer limit, not a measured semantic discrepancy; the final
  test observer wait is aligned to the model's 30-second runtime limit. The runtime was unchanged.
