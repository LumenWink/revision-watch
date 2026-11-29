# Review-first strict console experiment

Historical research workflow. The standard V10 console is review-only for verified publisher projects.
Use the disposable synthetic script to reproduce this exact write path; see [current approvals](APPROVALS.md).

V9 does not give the notice, model, source signature or finality signature independent permission to write. A strict field requires an operator-enabled scope, both V8 proofs, an independently pre-existing versioned decision captured by the local operator, the local model's approval, the same current baseline/revision, and an unchanged stop/permission state. The system atomically consumes the one matching decision when it actually writes. Multiple still-active decisions on a baseline are a conflict, even if one has the proposed new date.

When a source-authenticated, in-scope notice lacks the necessary authority, the worker still processes the notice into a **read-only candidate**. The Review pane can show the exact original excerpt and digest, scoped old and proposed instants where unambiguous, and the model's advisory assessment. Ambiguous or unsafe text may show only a hold reason and retained source evidence. A human can archive findings or dismiss the review; neither action can grant permission. The admitted job cannot become writable after the operator adds authority, even if it is still queued. Operators must make a separate new intake with valid proof; historical jobs are not replayed. The loopback GUI uses the existing signed envelope upload; approval enrollment is intentionally CLI-only. No tools or network authority are given to the model.

## Record an existing decision

Use a decision artifact produced and already adopted independently of the notice (for example, an exported minute/decision register row maintained by the authorized office). A local operator must verify its origin and that it genuinely documents an adopted decision. Do not use the notice itself, a model explanation, or a second assertion copied from the notice as evidence.

The bounded UTF-8 JSON artifact has exactly: `project`, `field`, `reference`, `old`, `new`, `revision`, `effective_at`, `expires_at`, `status` (must be `adopted`), `approved_at`, and `issuer`. Instants use explicit ISO offsets; timestamps with `_at` are integer Unix seconds. Values from the independent record must match the explicit operator command:

```sh
python3 console_core.py --root WORKSPACE record-approval PROJECT FIELD DECISION.json \
  --reference DECISION_ID --old OLD_ISO --new NEW_ISO --revision CURRENT_REV   --effective-at EFFECTIVE_UNIX --expires-at EXPIRY_UNIX
```

An approval must already be effective, have an approved time no later than its effective time, be unexpired, match the exact current numbered baseline, and have a previously unused reference and digest in this project. The approval record and both authenticated proofs must be current at intake and at actual write. A matching digest with the notice cannot count as an independent artifact. Revoke using `console_core.py --root WORKSPACE revoke-approval PROJECT APPROVAL_ID`; affected work is interrupted rather than promoted. The record is preserved for audit. V8 issuer and signature steps are documented separately in [V8-FINALITY.md](V8-FINALITY.md).

## Limits

The registry verifies format, date agreement, recorded chronology, distinct bytes, current state, and operator intent. It does not verify that a named issuer really authored JSON supplied by the local operator, prove that two byte-distinct artifacts are factually independent, or defend against the local verifier administrator. The operator is part of the trust boundary. Public monitoring and unsigned intake remain non-writing. The synthetic sandbox remains isolated and cannot enroll a strict approval record. The standalone `agent.py` remains a legacy prototype; it is not the strict console.
