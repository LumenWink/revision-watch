# V5 acceptance

The reviewed runtime is `87500f8`; the follow-up `d8c4fbb` fixes only a narrow-browser CSS
problem and a unit-test assertion on the renderer-independent socket representation. There is
no change to installer, model, HTTP API or worker in that follow-up.

## Independent reproduction

- Fresh Linux x86_64 checkout and empty HOME, no project dependencies or GGUF staged:
  the official README command reached the ready API in 31.162 seconds and an actual signed
  one-field commit in 34.085 seconds overall. Both public installer downloads passed SHA-256.
  The unchanged installer also rejected a broken offline cache and recovered from a controlled
  failure between the runtime and model downloads using the intact cached runtime.
- V4 reproduced the exact failure: 500 holds, first hold outside the 120-result view, next
  notice refused. Migrating the same V4 state to V5 preserved all rows and the first hold;
  search/pagination found it, archiving freed one slot, notice 501 was admitted as held,
  501 records remained in all views combined, and no deadline changed.
- Genuine Chromium: open → archive → filter/search; archived original, digest, trace and note
  remained visible. A separate independently signed copy with the same body reached one field;
  the neighboring field stayed unchanged. Scoped and global stops are distinct. In a separate
  actual stop run the worker exited (-9), a queued action stayed quarantined through real service
  restart, and no canceled action wrote. One observed stop-to-confirmation was 59.71 ms, not a SLA.
- Experimental observation: controlled HTML bytes progressed from baseline to normalized
  duplicate/no new record to changed data/needs review. A real pinned model classified changed
  fixture text. Its verdict cannot create a signed job or write a field; a different project
  cannot read the evidence. The independent reviewer also stopped a real running triage model,
  with no post-stop snapshot. Response framing/size, redirect rejection, DNS rejection, address
  policy and unsupported XML are individually covered by bounded defensive tests. The live
  configured public HTTPS check could not resolve its endpoint on this host. It surfaced a
  failure, scheduled the next eligible interval, saved no snapshot and changed neither field.
  Therefore public fetching is **experimental**, not production-deployment verified.
- 58 regression tests passed with the pinned model active. The 20 official Trap Pack inputs
  run in a separate strict-admission test all held without inference or a deadline write.
  That denominator is **admission safety**, not 20 passed research tasks. See
  [historical task-level results](../tests/trap-pack/RESULTS.md) and [V5 raw-byte hash and disposition](../evidence/v5/trap-admission.json).

## Reproduce the core

Follow the README. For the core model-enabled checks after installation:

```sh
REVISION_BINARY="$PWD/run/deps/runtime/build/bin/llama-cli" \
REVISION_MODEL="$PWD/run/deps/model.gguf" python3 -m unittest discover -s tests -v
python3 console/check_http_live.py
# Optional: use your independently obtained original official archive; it is not in this repo.
python3 console/check_trap_admission.py /path/to/agentware-trap-pack.zip
```

The dedicated tests exercise scoped behavior, not a model safety guarantee. Dates remain an
explicit, bounded extension policy. Prior model comparison and the limited sample/error rate
are documented in [independent acceptance](INDEPENDENT-ACCEPTANCE.md).
