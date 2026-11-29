# V6 private release acceptance

Runtime candidate `661292b` received independent Chromium and defensive review; final runtime
`ae0009b` adds two narrow explicit non-ratification/rescission vetoes and their tests, without
changing the browser, installation, or permission and transaction mechanics. These are
single-environment observations, not a warranty of correct decisions on arbitrary notices.

| Check | Observed result |
| --- | --- |
| Cross-project agenda | Different scopes and real UTC times were drawn from SQLite. Past and 30-day filters, oldest-first date ordering, current-date CSV, and two explicit sandbox/strict projects worked. CSV did not change the database and excludes actor and source text. |
| Expiring earlier change | Earlier notice without grant held. The independently operated browser then approved one exact revision and the local publisher CLI signed a new body. Real Qwen accepted; only meeting moved 3 days earlier (2.335 s in that run), sibling unchanged and second advance held. |
| Stop and expiry | Project/field/stop revocations retire grants under the SQLite writer lock; a running model was terminated on revoke. Tests independently exercised grant and envelope expiration at commit. Actual workspace stop killed an active model (-9), and a new service process retained queue quarantine. |
| Public observation | Controlled HTML + real local model verified baseline, changed material, no duplicate for nav/sidebar-only changes, backoff and next eligibility, original hash, and a project-bound read-only close. Source review affected counts, never signed work. A permitted real URL failed OS DNS before TLS on this host. No successful live HTML or RSS transport is claimed. |
| Mobile | Independent Chromium compared layout at 375 and 420 px, including Agenda, controls and Public Sources; no page-level overflow or JS errors in tested views. |
| Historical capacity | V5 500/120 regression survives: hold archiving releases active capacity and retains the signed/unsigned bytes already admitted, metadata and audit. |
| Cold Linux install | Detached exact runtime, empty HOME, pinned downloads 509,301,353 bytes; model-ready 33.980 s, then signed commit in 2.573 s (about 36.6 s from launch); complete probe exited 0. Largest observed child RSS 591,280 KiB, not aggregate. |
| Full regression | 64 local tests, including live pinned model runs. Separately 20 original Trap Pack files held on admission without deadline mutation or inference. This is not a functional pass of the 20 organizer tasks. |

## Semantic limits

An independent pre-labeled 16-case synthetic V5 comparator saw the model veto a plausible quotation,
but it also wrongly held five of seven genuine cases, while two nonoperative cases made it to the
shadow write boundary. A separate six-case V6 shadow set exposed an unresolved recommendation
and one valid UTC false hold. We added explicit non-ratification and cancellation guards.
Targeted recheck of those same six held all four cases intended to hold and one of the two genuine
cases still held at the model. That is a **targeted retest**, not a general accuracy estimate, and
none of the shadow runs wrote. See the aggregate/reason evidence. The signed publisher must truly
issue the revision, registration fixes the destination, known contradictions hold, and unusual or
uncertain notices can require intervention. The local model has no power to grant authorization.

## Reproduce

Use documented Linux setup. In the same checkout after installation:

```sh
REVISION_BINARY="$PWD/run/deps/runtime/build/bin/llama-cli" \
REVISION_MODEL="$PWD/run/deps/model.gguf" python3 -m unittest discover -s tests -v
python3 console/check_http_live.py
# Optional: original official ZIP that you obtained independently:
python3 console/check_trap_admission.py /path/to/agentware-trap-pack.zip
```

The browser demo is a genuine test with two synthetic publishers and real model / database. Its
unattended runs show actual trigger → result; an independently controlled source fixture is never
presented as a successful live fetch. Only Linux x86_64 was used, never the owner's personal device.
