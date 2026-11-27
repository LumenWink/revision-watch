"""Read-only decision boundary for one authorized deadline in a local registry."""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import re

STAMP = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})"
MOVE = re.compile(rf"\b(?:from|was)\s+({STAMP})\s+(?:to|now)\s+({STAMP})(?![\d:+-])", re.I)
KEY = re.compile(r"[a-z0-9][a-z0-9 -]{0,59}", re.ASCII)
MAX_SOURCE_BYTES = 10_000
MAX_EXTENSION_DAYS = 90
# Negative signals are defensive vetoes, not positive proof of authenticity.
NONFINAL = re.compile(
    r"\b(?:awaiting approval|pending approval|subject to approval|would take effect|"
    r"only if|withdrawn|rescinded|not (?:approved|final|changed|effective|in force)|"
    r"(?:dates?|deadlines?) remain(?:s)? (?:in force|unchanged))\b", re.I)


@dataclass(frozen=True)
class Authorization:
    item_id: str
    label: str
    field: str
    source: str
    current: str
    revision: int

@dataclass(frozen=True)
class Evidence:
    line: int
    excerpt: str
    old: datetime
    new: datetime

@dataclass(frozen=True)
class Review:
    reason: str
    digest: str
    evidence: tuple[Evidence, ...]

def timestamp(s: str) -> datetime:
    if re.fullmatch(STAMP, s) is None:
        raise ValueError("An explicit valid ISO 8601 timezone is required.")
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)

def mentions(line: str, target: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(target)}(?![\w-])", line, re.I) is not None

def review(auth: Authorization, intake_source: str, document: str) -> Review:
    """The source identifier comes from the trusted intake, never from document text."""
    raw = document.encode("utf-8")
    digest = sha256(raw).hexdigest()
    if intake_source != auth.source:
        return Review("source_not_authorized", digest, ())
    if (not KEY.fullmatch(auth.label.lower()) or not KEY.fullmatch(auth.field.lower())
            or type(auth.revision) is not int or auth.revision < 1):
        return Review("invalid_authorization", digest, ())
    if not raw or len(raw) > MAX_SOURCE_BYTES or any(ord(c) < 32 and c not in "\n\r\t" for c in document):
        return Review("unsupported_document", digest, ())
    if NONFINAL.search(document):
        return Review("conditional_or_withdrawn_notice", digest, ())
    lines = [(i, line.strip()) for i, line in enumerate(document.splitlines(), 1)
             if mentions(line, auth.label) and mentions(line, auth.field)]
    candidates = []
    for n, line in lines:
        matched = MOVE.findall(line)
        if not matched:
            # Relevant commentary without a complete explicit change is not authorization.
            continue
        # A line may contain other task fields nearby; do not infer ownership
        # of a date from co-occurrence alone.
        if re.search(r"\b(?:registration|kickoff|code freeze|internal prep|award|payment)\b",
                     line, re.I):
            return Review("ambiguous_field_ownership", digest, ())
        if len(matched) != 1:
            return Review("ambiguous_date_pair", digest, ())
        try:
            old, new = map(timestamp, matched[0])
        except ValueError:
            return Review("invalid_source_time", digest, ())
        candidates.append(Evidence(n, line, old, new))
    if not candidates:
        return Review("no_explicit_scoped_revision", digest, ())
    if len({(e.old, e.new) for e in candidates}) != 1:
        return Review("conflicting_revisions", digest, ())
    try:
        current = timestamp(auth.current)
    except ValueError:
        return Review("invalid_authorized_time", digest, ())
    old, new = candidates[0].old, candidates[0].new
    if old != current:
        return Review("baseline_mismatch", digest, ())
    if new == old:
        return Review("same_instant_no_revision", digest, ())
    days = (new - old).total_seconds() / 86400
    if not 0 < days <= MAX_EXTENSION_DAYS:
        return Review("out_of_scope_date_change", digest, ())
    return Review("eligible_for_semantic_review", digest, tuple(candidates))
