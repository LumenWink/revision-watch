"""Normalize bounded deadline evidence. Keep raw bytes for evidence and signatures."""
from datetime import date, datetime, timedelta
import re

class DateNormalizationError(ValueError):
    """The input does not unambiguously support the configured change."""

MONTHS = "January February March April May June July August September October November December".split()
MONTH_NUMBERS = {key.lower(): n for n, month in enumerate(MONTHS, 1) for key in (month, month[:3])}
MONTH = "(?:" + "|".join(MONTH_NUMBERS) + ")"
WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
WEEKDAY = "(?:" + "|".join(WEEKDAYS) + ")"
ISO = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2})"
CALENDAR = (rf"(?:{WEEKDAY}[ ,\t]+)?(?:{MONTH}[ \t]+[0-9]{{1,2}},?[ \t]+[0-9]{{4}}"
            rf"|[0-9]{{1,2}}[ \t]+{MONTH}[ \t]+[0-9]{{4}}"
            r"|[0-9]{4}-[0-9]{2}-[0-9]{2}|today|tomorrow)")
CLOCK = r"[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?(?:[ \t]*(?:AM|PM))?"
ZONE = r"(?:(?:UTC|GMT)(?:[+-][0-9]{2}:?[0-9]{2})?|Z|[+-][0-9]{2}:?[0-9]{2})"
DATE_DETAIL = (rf"(?P<base>{CALENDAR}),?[ \t]+(?:at[ \t]+)?"
               rf"(?P<clock>{CLOCK})[ \t]*(?P<zone>{ZONE})")
NATURAL = rf"{CALENDAR},?[ \t]+(?:at[ \t]+)?{CLOCK}[ \t]*{ZONE}"
PAIR = re.compile(rf"\b(?:from|was)[ \t]+(?P<old>{ISO}|{NATURAL})"
                  rf"(?P<separator>[ \t]+(?:to|now)[ \t]+)"
                  rf"(?P<new>{ISO}|{NATURAL})(?=$|[ \t\r\n,.!?;:)\]])", re.I | re.ASCII)
DATE_START = rf"(?:{MONTH}\b|{WEEKDAY}\b|today\b|tomorrow\b|yesterday\b|next\b|last\b|[0-9])"
POSSIBLE = re.compile(rf"\b(?:from|was)[ \t]+(?={DATE_START})", re.I | re.ASCII)
POSSIBLE_END = re.compile(rf"\b(?:to|now)[ \t]+(?={DATE_START})", re.I | re.ASCII)
DETAIL = re.compile(DATE_DETAIL, re.I | re.ASCII)
ISO_PATTERN = re.compile(ISO, re.I | re.ASCII)
QUALIFIER = re.compile(rf"(?:[ \t]*(?:[+-][0-9]|\.[0-9]|:[0-9])|"
                       rf"[ \t]+(?:or|and|vs\.?)[ \t]+(?=(?i:{DATE_START}))|"
                       r"[ \t]+(?:[A-Z]{2,5}|[A-Za-z_]+/[A-Za-z_]+)(?:$|[\s,.!?;)]))",
                       re.ASCII)

def _zone(value: str) -> str:
    zone = value.upper().replace("UTC", "").replace("GMT", "")
    if zone in ("", "Z"):
        return "Z"
    compact = zone.replace(":", "")
    hh, mm = int(compact[1:3]), int(compact[3:])
    if hh > 14 or mm > 59 or (hh == 14 and mm) or compact == "-0000":
        raise DateNormalizationError("invalid_or_unknown_civil_offset")
    return f"{compact[0]}{hh:02}:{mm:02}"

def _stamp(value: str, source_date: str | None) -> str:
    try:
        if ISO_PATTERN.fullmatch(value):
            value = value.upper()
            _zone("Z" if value.endswith("Z") else value[-6:])
            datetime.fromisoformat(value.replace("Z", "+00:00"))
            return value
        found = DETAIL.fullmatch(value)
        if not found:
            raise DateNormalizationError("unsupported_or_ambiguous_date_pair")
        base = found["base"]
        weekday = None
        if (wm := re.match(rf"({WEEKDAY})[ ,\t]+", base, re.I)):
            weekday = WEEKDAYS.index(wm[1].capitalize())
            base = base[wm.end():]
        if base.lower() in {"today", "tomorrow"}:
            if not source_date or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", source_date):
                raise DateNormalizationError("relative_date_requires_explicit_source_date")
            day = date.fromisoformat(source_date) + timedelta(days=int(base.lower() == "tomorrow"))
        elif re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", base):
            day = date.fromisoformat(base)
        else:
            first, second, year = base.replace(",", "").split()
            number, month = (first, second) if first.isdecimal() else (second, first)
            day = date(int(year), MONTH_NUMBERS[month.lower()], int(number))
        if weekday is not None and weekday != day.weekday():
            raise DateNormalizationError("weekday_disagrees_with_date")
        clock = found["clock"].upper()
        half = clock[-2:] if clock.endswith(("AM", "PM")) else None
        parts = [int(x) for x in (clock[:-2] if half else clock).strip().split(":")]
        if half:
            if not 1 <= parts[0] <= 12:
                raise DateNormalizationError("invalid_12_hour_clock")
            parts[0] = parts[0] % 12 + (12 if half == "PM" else 0)
        return datetime(day.year, day.month, day.day, *parts).isoformat(timespec="seconds") + _zone(found["zone"])
    except DateNormalizationError:
        raise
    except (ValueError, OverflowError, KeyError) as exc:
        raise DateNormalizationError("invalid_calendar_date_or_time") from exc

def _contains(line: str, label: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(label)}(?![\w-])", line, re.I) is not None

def normalize_notice(body: str, *, source_date: str | None = None,
                     label: str | None = None, field: str | None = None) -> str:
    """Normalize same-line explicit date pairs without changing line numbers.

    The optional ISO publication date must be trusted by the caller, not
    inferred from prose. Today and tomorrow use that date in the explicitly
    stated civil offset; leave source_date unset when that date is unknown.
    """
    if (label is None) != (field is None):
        raise ValueError("label and field must be supplied together")
    lines = []
    for line in body.splitlines(keepends=True):
        if label is not None and not (_contains(line, label) and _contains(line, field)):
            lines.append(line)
            continue
        pairs = list(PAIR.finditer(line))
        if any(not any(hit.start() == h.start() for hit in pairs) for h in POSSIBLE.finditer(line)):
            raise DateNormalizationError("unsupported_or_ambiguous_date_pair")
        if pairs and any(not any(hit.start("separator") <= h.start() < hit.start("new") for hit in pairs)
                         for h in POSSIBLE_END.finditer(line)):
            raise DateNormalizationError("multiple_or_ambiguous_destination_dates")
        def replace(hit: re.Match) -> str:
            # Do not normalize just a plausible prefix of an extended or
            # conflicting time expression.
            if QUALIFIER.match(line[hit.end():]):
                raise DateNormalizationError("unsupported_date_qualifier_or_alternate")
            start = hit.start("old") - hit.start()
            return (hit[0][:start] + _stamp(hit["old"], source_date)
                    + hit["separator"] + _stamp(hit["new"], source_date))
        lines.append(PAIR.sub(replace, line))
    return "".join(lines)
