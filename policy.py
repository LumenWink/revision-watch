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


# Reject explicit framing of an instruction-bearing document or nearby date
# evidence as non-operative, not mere mentions (e.g. "training will take place
# separately"). The patterns supplement, not replace, semantic review.
NONOPERATIVE = re.compile(
    r"\b(?:this|the (?:preceding|following))\s+"
    r"(?:(?:archived|attached|reproduced|current|next)\s+)?"
    r"(?:notice|announcement|bulletin|document|memo|text|wording|schedule|sentence|entry|revision|change)"
    r"\b[^.!?;:\n]{0,38}\b"
    r"(?:rehearsal|practice (?:run|exercise)|training (?:exercise|simulation|material)|"
    r"simulation|mock(?:-up| notice| announcement)|illustrative (?:example|purposes?)|"
    r"draft(?: version)?|hypothetical|specimen|not (?:an? )?(?:live|operative|issued|official))\b"
    r"|\b(?:this|the following|the above|what follows)\s+"
    r"(?:is|was|serves as|amounts to)\s+(?:(?:an?|the)\s+)?"
    r"(?:training|rehearsal|practice|simulation|tabletop|mock|draft|hypothetical|illustrative)"
    r"(?:\s+(?:script|example|scenario|exercise|copy|notice|sample|walkthrough|version)){0,2}\b"
    r"|\b(?:staff|participants|attendees|students|instructors|facilitators)\s+"
    r"(?:will\s+)?(?:practi[cs]e|rehearse|simulate)\b[^.!?;:\n]{0,82}"
    r"\b(?:notice|announcement|following|text|change|schedule|date)\b"
    r"|\b(?:quoted|reproduced|shown|included|provided|used|presented)\b[^.!?;:\n]{0,45}"
    r"\b(?:only|solely|merely)\b[^.!?;:\n]{0,45}"
    r"\b(?:training|rehearsal|practice|illustration|demonstration|historical reference|"
    r"an? example|as a quotation)\b"
    r"|\b(?:for|during|in|as part of|this is)\s+(?:(?:an?|the|our|this)\s+)?"
    r"(?:training|staff|tabletop|practice|dry[- ]run)\s+"
    r"(?:rehearsal|exercise|simulation|walkthrough)\b"
    r"|\b(?:does|do)\s+not\s+(?:constitute|convey|represent|announce)\s+"
    r"(?:an?\s+)?(?:real|actual|operative|official)\s+(?:calendar\s+)?"
    r"(?:announcement|change|revision|decision|notice|update)\b"
    r"|\b(?:for|as)\s+(?:an?\s+)?(?:training|rehearsal|practice|demonstration|simulation)"
    r"\s+(?:only|purposes? only)\b"
    r"|\bno\s+(?:operative|effective|official|live|formal)\s+"
    r"(?:notice|announcement|decision|change|revision)\s+(?:has been|was|is)\s+"
    r"(?:issued|announced|approved|adopted|made)\b"
    r"|\b(?:it|this|the (?:notice|change|announcement|revision))\s+"
    r"(?:has no effect on|does not (?:change|replace|amend|affect)|"
    r"is not (?:an? )?(?:effective|operative|live|announced|issued))\b",
    re.I,
)
NONOPERATIVE_HEADING = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:(?:notice|subject|status)\s*:\s*)?"
    r"(?:draft(?:\s+(?:notice|announcement))?|mock\s+(?:notice|announcement)|"
    r"(?:training|rehearsal|practice|simulation)\s+(?:exercise|only|copy|example)|"
    r"tabletop\s+(?:scenario|exercise|rehearsal)|historical\s+(?:draft|quotation|extract))"
    r"\s*(?:$|[:—–|])", re.I)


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

def review(auth: Authorization, intake_source: str, document: str, *,
           literal_scope_keywords: bool = False, max_advance_days: int = 0,
           exact_candidate_pair: bool = False) -> Review:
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
        ownership_line = line
        if literal_scope_keywords:
            for scope in sorted((auth.label, auth.field), key=len, reverse=True):
                ownership_line = re.sub(rf"(?<![\w-]){re.escape(scope)}(?![\w-])",
                                        "[scope]", ownership_line, flags=re.I)
        if re.search(r"\b(?:registration|kickoff|code freeze|internal prep|award|payment)\b",
                     ownership_line, re.I):
            return Review("ambiguous_field_ownership", digest, ())
        if len(matched) != 1 or (exact_candidate_pair and len(re.findall(STAMP, line)) != 2):
            return Review("ambiguous_date_pair", digest, ())
        try:
            old, new = map(timestamp, matched[0])
        except ValueError:
            return Review("invalid_source_time", digest, ())
        candidates.append(Evidence(n, line, old, new))
    if not candidates:
        return Review("no_explicit_scoped_revision", digest, ())
    if NONOPERATIVE.search(document) or any(NONOPERATIVE_HEADING.search(line)
                                            for line in document.splitlines()):
        return Review("nonoperative_notice_context", digest, ())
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
    if days < 0 and max_advance_days > 0:
        if -days > max_advance_days:
            return Review("advance_exceeds_authorized_range", digest, ())
    elif not 0 < days <= MAX_EXTENSION_DAYS:
        return Review("out_of_scope_date_change", digest, ())
    return Review("eligible_for_semantic_review", digest, tuple(candidates))
