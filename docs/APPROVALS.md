# Approval evidence in the review-first console

Open a **verified publisher** project, enable the exact field’s review scope in **Settings**,
and submit a signed notice. If the subject, field and exact dates are unambiguous, **Needs review**
can show the proposed change, source excerpt, and local model assessment. No approval,
comment, model verdict, new intake or clipboard paste can change a verified project’s
formal dates from the standard product console. The test sandbox is separate.

## Where records come from

A local operator independently verifies the original decision in the issuing office’s
signed system, authoritative minutes or existing registry. Confirm the issuer, decision
reference, scope and exact baseline/date pair, adopted status, when it became effective,
and when this approval record expires. A copied notice, model suggestion, or the
fact that two files have different hashes is not corroboration.

An existing approvals system can export the bounded JSON row described in the
[historical protocol](V9-REVIEW-FIRST.md). There is no native approval-service integration
or verification of the issuer label; the local operator controls enrollment. Do not enter
keys or private file paths in the browser.

```sh
python3 console_core.py --root WORKSPACE import-approval PROJECT_ID FIELD_ID DECISION.json \
  --sha256 OPERATOR_VERIFIED_DIGEST
```

Use the digest of the exact separately verified file, not the candidate notice. Import
does not replay a notice, touch the tracked baseline, or create an approval in the issuing
organization. Records must already be effective and not expired when loaded; a proposed
or scheduled future decision does not count. The UI can distinguish an inactive
record from a current match. A valid match is evidence for review only.

## Read, retire and preserve

The **Approvals** tab has project-scoped pagination, field and status filters, and searches
reference, digest or field. The detail view checks the stored bytes against the stored digest.
A candidate-to-approval match shows exact dates and current baseline; archived evidence remains
readable for audit. The next regular update does not undo an archive.

Trusted operator commands (no browser write endpoint):

```sh
python3 console_core.py --root WORKSPACE revoke-approval PROJECT_ID APPROVAL_ID
python3 console_core.py --root WORKSPACE archive-approvals PROJECT_ID
umask 077
python3 console_core.py --root WORKSPACE export-approval PROJECT_ID APPROVAL_ID > exact-record.json
```

Archive is one-way and only covers consumed, revoked or expired records. An archived expired
record is terminally retired even if the wall clock is wound back. Originals, one-use receipts
and prior decision references are retained. There are 500 active-list slots and 5,000 total
records per project. Nothing automatically deletes evidence. Keep the workspace private;
exported artifacts may be sensitive. Restore, backup/merge and downgrade are not approval
lifecycle operations. Use the separately preserved V9 only in a different workspace. Do not
reuse the same data directory with older code.
