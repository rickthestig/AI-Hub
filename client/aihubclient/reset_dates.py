"""The day a limit message names, for switch_return.parse_reset (client aihub-1.102.0): "resets 2027-01-01 00:00 UTC", "resets Dec 30, 3pm (America/Chicago)"."""
import contextlib
import re
from datetime import datetime, timedelta, timezone

MONTHS = ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec')
_CLOCK = r'(?:[T,]?\s*(?:at\s+)?(?P<hour>\d{1,2})(?::(?P<minute>\d{2})(?::\d{2}(?:\.\d+)?)?\s*(?P<half>am|pm)?|\s*(?P<half2>am|pm))\b)?'
_ZONE = r'(?:\s*\(\s*(?P<zone>[^)\n]{1,40}?)\s*\)|\s*(?P<zone2>(?:UTC|GMT|Z)(?:[+-]\d{1,2}(?::?\d{2})?)?|[+-]\d{2}:?\d{2})(?![\w:]))?'
RESET_DATES = tuple(re.compile(r'(?:\bresets?|\btry again|\bavailable again|\brenews?)\s*(?:at|on|after)?\s*:?\s*' + day + _CLOCK + _ZONE, re.I) for day in (   # aihub-1.102.0
    r'(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})(?!\d)',
    r'(?P<name>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?:uary|ruary|ch|il|e|y|ust|t|tember|ober|ember)?\.?\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?(?![\d:])(?:,?\s+(?P<year>\d{4})(?!\d))?'))


def reset_date(text, now):
    """The moment after a "resets" that names a day: "2027-01-01 00:00 UTC", "2027-01-01T00:00:00Z", "Jan 1, 2027", "Dec 30, 3pm (America/Chicago)". Without a time
    it is the start of that day, without a zone this computer's. None when there is none, or it is past or too far off
    (400 days; 45 for a day without a year, or one that has just been would count as next year's)."""
    for pattern in RESET_DATES:
        for m in pattern.finditer(text):
            got = m.groupdict()
            month = MONTHS.index(got['name'].lower()) + 1 if got.get('name') else int(got['month'])
            hour, minute = int(got['hour'] or 0), int(got['minute'] or 0)
            half = (got['half'] or got['half2'] or '').lower()
            if half:
                hour = hour % 12 + (12 if half == 'pm' else 0)
            tz = zone(got['zone'] or got['zone2'] or '')
            year = int(got['year']) if got['year'] else datetime.fromtimestamp(now, tz).year
            for y in (year,) if got['year'] else (year, year + 1):   # a day without a year is the next one of that name
                with contextlib.suppress(ValueError, OverflowError, OSError):
                    at = datetime(y, month, int(got['day']), hour, minute, tzinfo=tz).timestamp()
                    if now < at < now + (400 if got['year'] else 45) * 86400:
                        return at
    return None


def zone(label):
    """The time zone a limit message names (UTC, GMT, UTC+2, +02:00, America/Chicago); None when it names none that is known: this computer's own."""
    label = (label or '').strip()
    if not label:
        return None
    up = label.upper()
    if up in ('UTC', 'GMT', 'Z'):
        return timezone.utc
    om = re.fullmatch(r'(?:UTC|GMT|Z)?([+-])(\d{1,2})(?::?(\d{2}))?', up)
    if om:
        sign = 1 if om.group(1) == '+' else -1
        mins = int(om.group(3) or 0)
        if mins < 60:
            with contextlib.suppress(ValueError):
                return timezone(timedelta(seconds=sign * (int(om.group(2)) * 3600 + mins * 60)))
        return None
    with contextlib.suppress(Exception):
        from zoneinfo import ZoneInfo
        return ZoneInfo(label)
    return None
