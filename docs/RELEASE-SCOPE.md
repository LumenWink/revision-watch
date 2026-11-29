# Release scope and tradeoffs

> **V9 strict console:** source-only authenticated notices can produce read-only candidates;
> live writes also require independent finality and a matching already-effective operator-verified
> decision. See [V9 review-first scope](V9-REVIEW-FIRST.md). Older examples below are historical where they differ.


| Area | Delivered | Limit |
| --- | --- | --- |
| First use | Optional example on the real local queue and database; ordinary projects start write-disabled. | Linux x86_64 independently observed only. |
| Authenticated acquisition | Enrolled local publisher signs exact project/field notices, including expiry and intended status; foreground browser is not required. | HTTPS and a human review annotation are not signatures. |
| Experimental observation | Plain UTF-8, static HTML, RSS and Atom at user-configured final HTTPS URLs; scheduled, bounded, evidence-preserving, no business writes. | Direct public HTTPS required and did not succeed in the test host's DNS environment. Controlled response tests are not Internet deployment proof. No redirect, proxy, JavaScript, private host, login, calendars, mail or crawler. |
| Review | Open and archived views, searchable reason/label/digest/trace metadata, stable result pages, plain notes and supplemental evidence; close held cases to release active slots. | A receipt is immutable, not a replay or authorization. For a new attempt, obtain a fresh signed notice with the current exact baseline. |
| Write scope and dates | Narrow explicit scoped changes: extensions, and temporary opt-in earlier revisions as described below. Supported English wording uses old and new date/time/zone. Model helps judge intent. | No ungranted shortening, unanchored relative time, general arbitrary writes or automatic stale replay. |

## Observation is not authority

The public watcher resolves A/AAAA, rejects the result if any returned address is not ordinary public
unicast, connects to the exact admitted address, and verifies TLS against the original hostname.
It refuses redirects, credentials, custom ports, unsupported content, compressed bodies and
mixed framing; it does not recursively fetch, render web content, or read publisher keys.
A per-fetch subprocess has a 12-second deadline and body cap of 256 KiB. Sources hold a minimum
5-minute interval and at most three configured endpoints per project. No remote-origin outage causes
a compensating business write. Model output is a two-label *triage signal*, never a right to issue
a trusted notice or change a deadline. Source snapshots are the original bytes for accepted UTF-8
representations; HTML is not executed, whitespace and non-visible script/head text are ignored
for comparison. Minor content ordering changes can be flagged and very large pages are rejected.

The supervisor serializes observation starts and saves against the same database transaction as
project/workspace stops. Stop disables configured watches and terminates active child work; it
does not discard saved evidence. A project needs explicit recovery and watch re-enablement.
The workspace switch cannot grant a source a signing or writing capability.

## Retention and restart

A project has 500 unresolved or in-flight notice slots. Archiving terminal holds frees slots
while retaining the initial job, independent annotations, original digest and event trail.
The notice history guard is 5,000 retained notices per project and 20,000 per workspace.
Observation retains up to 64 snapshots per source and 64 MiB of snapshot bodies per workspace
(excludes database and audit overhead). At these retention limits the service pauses source
acquisition or rejects new notice jobs without deleting existing evidence. Copy the stopped
state directory for an operator-controlled backup before creating a fresh workspace. There is no
automatic deletion, export/import migration, rollover over these limits, or historical re-signing.

References: [HTTP Semantics RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html) ·
[HTTP Message Signatures RFC 9421](https://www.rfc-editor.org/rfc/rfc9421.html).

## V6 additions and remaining gaps

- **Agenda** groups all explicitly registered schedule fields from any project label and
  supports a read-only CSV export. The CSV does not export evidence or credentials.
- **Bounded earlier revision** requires an explicit, field-scoped, one-use grant, an exact prior
  revision, a newly issued signed body with grant binding, and an earlier future timestamp no more
  than seven days away from the registered date. That does not enable other actions or restore
  authorization on restart. Existing projects retain their prior extension-only default. Multiple
  targets on one candidate line remain ambiguous; no atomic multi-field changes are shipped.
- **Public observations** now filter common navigation/sidebar/footer and prefer the main HTML
  landmark, show last check and an eligible retry, and retain human closure receipts separately
  from signed work. Repeated failures back off up to 24 hours without storing an invented snapshot.
  Runtime DNS access in this validation setting failed before TLS; successful live Internet HTML
  and RSS are unverified. The watchdog remains an opt-in experiment, not the basis for a date.
- **Platform** remains Linux x86_64 (local x86_64 pinned runtime and Linux parent-death guards for
  both worker and model). Intel Mac/Apple Silicon and Docker are not verified or claimed. A VM
  could be a future separate test path; replacing llama.cpp alone is not equivalent stop behavior.
- **Preservation** adds no backup restore, automatic eviction, old queue replay, or calendar/live
  integrations. Source, notice and audit retention bounds remain as before. No cryptographic
  publisher proof is replaced by manual review, TLS or a model judgment.
