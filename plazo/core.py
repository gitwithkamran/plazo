from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field, asdict
from datetime import date, datetime, timedelta, timezone

MONTHS = {
    # Spanish
    "enero": 1, "ene": 1, "febrero": 2, "feb": 2, "marzo": 3, "mar": 3, "abril": 4, "abr": 4,
    "mayo": 5, "may": 5, "junio": 6, "jun": 6, "julio": 7, "jul": 7, "agosto": 8, "ago": 8,
    "septiembre": 9, "setiembre": 9, "sep": 9, "sept": 9, "set": 9, "octubre": 10, "oct": 10,
    "noviembre": 11, "nov": 11, "diciembre": 12, "dic": 12,
    # English
    "january": 1, "jan": 1, "february": 2, "march": 3, "april": 4, "apr": 4, "june": 6,
    "july": 7, "august": 8, "aug": 8, "september": 9, "october": 10, "november": 11,
    "december": 12, "dec": 12,
}
_MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))


class PlazoError(ValueError):
    """Raised when no date can be found in the text."""


@dataclass
class Deadline:
    iso: str                      # e.g. 2026-12-24T23:59:00+01:00
    utc: str                      # e.g. 2026-12-24T22:59:00Z
    zone: str                     # Europe/Madrid, Atlantic/Canary, UTC or a fixed offset
    date_text: str                # the part of the input the date was read from
    time_assumed: bool = False    # no time in the text: end of day was used
    year_assumed: bool = False    # no year in the text: next occurrence after `today`
    zone_assumed: bool = False    # no zone in the text: the default zone was used
    notes: list[str] = field(default_factory=list)

    def as_datetime(self) -> datetime:
        return datetime.fromisoformat(self.iso)

    def to_dict(self) -> dict:
        return asdict(self)


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def _last_sunday(year: int, month: int) -> date:
    d = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def _eu_summer(local: datetime, std_offset_h: int) -> bool:
    """EU rule: summer time from last Sunday of March 01:00 UTC to last Sunday of October 01:00 UTC."""
    y = local.year
    start = datetime.combine(_last_sunday(y, 3), datetime.min.time()) + timedelta(hours=1)
    end = datetime.combine(_last_sunday(y, 10), datetime.min.time()) + timedelta(hours=1)
    as_utc_std = local - timedelta(hours=std_offset_h)  # wall time read as standard time
    return start <= as_utc_std < end


ZONES = {"Europe/Madrid": 1, "Atlantic/Canary": 0}


def _offset_for(zone: str, local: datetime) -> timezone:
    if zone in ZONES:
        std = ZONES[zone]
        return timezone(timedelta(hours=std + (1 if _eu_summer(local, std) else 0)))
    if zone == "UTC":
        return timezone.utc
    m = re.fullmatch(r"([+-])(\d{2}):(\d{2})", zone)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        return timezone(sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3))))
    raise PlazoError(f"unknown zone {zone!r}")


def _find_zone(t: str) -> str | None:
    if re.search(r"canari|\bwest\b|\bwet\b", t):
        return "Atlantic/Canary"
    if re.search(r"peninsular|madrid|\bcest\b|\bcet\b|espana|spain|spanish time", t):
        return "Europe/Madrid"
    m = re.search(r"\b(?:gmt|utc)\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?", t)
    if m:
        return f"{m.group(1)}{int(m.group(2)):02d}:{int(m.group(3) or 0):02d}"
    if re.search(r"\b(?:utc|gmt|z)\b", t):
        return "UTC"
    return None


_TIME_RE = re.compile(
    r"(?:(?:a las|a la|hasta las|las|at|by|before|antes de las)\s+)?"
    r"\b(\d{1,2})(?:[:.h](\d{2}))?(?::(\d{2}))?\s*(?:(a\.?\s?m\.?|p\.?\s?m\.?)|h(?:oras|rs)?\b|horas?)"
    r"|\b(\d{1,2}):(\d{2})(?::(\d{2}))?\b"
)


def _find_time(t: str):
    if re.search(r"medianoche|midnight", t):
        return (23, 59, 59), "medianoche/midnight read as the end of that day"
    if re.search(r"mediodia|\bnoon\b", t):
        return (12, 0, 0), None
    for m in _TIME_RE.finditer(t):
        if m.group(1):
            h, mi, s, ampm = int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0), m.group(4)
        else:
            h, mi, s, ampm = int(m.group(5)), int(m.group(6)), int(m.group(7) or 0), None
        if ampm:
            pm = ampm.startswith("p")
            if h == 12:
                h = 0 if not pm else 12
            elif pm:
                h += 12
        if h == 24 and mi == 0:
            return (23, 59, 59), "24:00 read as the end of that day"
        if 0 <= h <= 23 and 0 <= mi <= 59 and 0 <= s <= 59:
            return (h, mi, s), None
    return None, None


def _find_dates(t: str):
    """Return every (year|None, month, day, span) found, in text order."""
    found = []
    # 24 de diciembre de 2026 / 24 dic. 2026 / 24 December 2026 / 1 al 24 de diciembre
    for m in re.finditer(rf"\b(\d{{1,2}})(?:º|o)?\s*(?:de\s+)?({_MONTH_RE})\.?(?:\s*(?:de|del|,)?\s*(\d{{4}}))?\b", t):
        found.append((int(m.group(3)) if m.group(3) else None, MONTHS[m.group(2)], int(m.group(1)), m.span()))
    # December 24, 2026 / Dec 24 2026
    for m in re.finditer(rf"\b({_MONTH_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s*(\d{{4}}))?\b", t):
        found.append((int(m.group(3)) if m.group(3) else None, MONTHS[m.group(1)], int(m.group(2)), m.span()))
    # 24/12/2026, 24-12-26, 24.12.2026 (day first, as used in Spain)
    for m in re.finditer(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})(?!\d)", t):
        y = int(m.group(3)); y = y + 2000 if y < 100 else y
        found.append((y, int(m.group(2)), int(m.group(1)), m.span()))
    # ISO 2026-12-24
    for m in re.finditer(r"\b(\d{4})-(\d{2})-(\d{2})(?!\d)", t):
        found.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), m.span()))
    found.sort(key=lambda x: x[3][0])
    # drop matches nested inside an earlier one (e.g. "2026-12-24" also seen as "26-12-24")
    out, last_end = [], -1
    for f in found:
        if f[3][0] >= last_end:
            out.append(f); last_end = f[3][1]
    # "del 1 al 24 de diciembre": a bare day before "al <day> de <month>" belongs to the same month
    return out


def parse(text: str, *, default_zone: str = "Europe/Madrid", today: date | None = None) -> Deadline:
    """Read the deadline (the LAST date mentioned, e.g. the end of a 'del 1 al 24' range) from text."""
    if not text or not text.strip():
        raise PlazoError("empty text")
    t = _fold(text)
    dates = _find_dates(t)
    if not dates:
        raise PlazoError(f"no date found in {text!r}")
    y, mo, d, span = dates[-1]
    notes: list[str] = []
    if len(dates) > 1:
        notes.append(f"{len(dates)} dates found; the last one was used as the deadline")
    year_assumed = y is None
    today = today or date.today()
    if year_assumed:
        y = today.year
        try:
            if date(y, mo, d) < today:
                y += 1
        except ValueError:
            pass
    try:
        day = date(y, mo, d)
    except ValueError as e:
        raise PlazoError(f"invalid date {d}/{mo}/{y}: {e}") from None
    hms, tnote = _find_time(re.sub(r"(\d)t(\d)", r"\1 \2", t))
    time_assumed = hms is None
    if time_assumed:
        hms = (23, 59, 59)
        notes.append("no time stated: end of day used")
    if tnote:
        notes.append(tnote)
    zone = _find_zone(t)
    zone_assumed = zone is None
    zone = zone or default_zone
    local = datetime(day.year, day.month, day.day, *hms)
    aware = local.replace(tzinfo=_offset_for(zone, local))
    return Deadline(
        iso=aware.isoformat(), utc=aware.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        zone=zone, date_text=text[span[0]:span[1]] if len(text) == len(t) else t[span[0]:span[1]],
        time_assumed=time_assumed, year_assumed=year_assumed, zone_assumed=zone_assumed, notes=notes)


def _ics_escape(s: str) -> str:
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = "".join(c for c in s if c == "\n" or c == "\t" or ord(c) >= 32 and ord(c) != 127)  # drop other control chars
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def to_ics(deadline: Deadline, summary: str, *, uid: str | None = None, alarm_hours: int = 24) -> str:
    """One VEVENT at the deadline (UTC), with a reminder `alarm_hours` before. CRLF line endings."""
    when = deadline.utc.replace("-", "").replace(":", "")
    uid = uid or f"{when}-{hashlib.sha1(summary.encode()).hexdigest()[:10]}@plazo"
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//plazo//EN", "BEGIN:VEVENT",
        f"UID:{uid}", f"DTSTAMP:{when}", f"DTSTART:{when}", f"DTEND:{when}",
        f"SUMMARY:{_ics_escape(summary)}",
        f"DESCRIPTION:{_ics_escape('Deadline read from: ' + deadline.date_text)}",
        "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_ics_escape(summary)}",
        f"TRIGGER:-PT{alarm_hours}H", "END:VALARM", "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"
