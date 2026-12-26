"""Why a run of an agent failed, in words for the person who sent the task (client aihub-1.102.0)."""
import re
import time

COLOURS = re.compile(r'\x1b(?:\[[0-9;:?]*[ -/]*[@-~]|\][^\x07\x1b]{0,300}(?:\x07|\x1b\\)|[@-Z\\-_])')
NO_KEY = re.compile(r'(?:missing|malformed|no)\b.{0,30}\b(?:authorization header|api[ _-]?key|credentials?)|api[ _-]?key.{0,20}(?:missing|not (?:set|found|configured))', re.I)


def no_colours(text):
    """What a program printed, without its colours."""
    return COLOURS.sub('', text or '')


def _day(until):
    t = time.gmtime(until - 120)   # parse_reset adds two minutes
    return time.strftime('%b ', t) + str(t.tm_mday) + (time.strftime(', %Y', t) if t.tm_year != time.gmtime().tm_year else '') + time.strftime(', %H:%M UTC', t)


def used_up(busy, verb=''):
    """The models that were out of usage before this one: [(label, until or None)], as "A until Jan 1, 2027, 00:00 UTC, B"."""
    return ', '.join(label + verb + (f' until {_day(until)}' if isinstance(until, (int, float)) else '') for label, until in busy)


def failure(busy, label, code, out, err):
    """Why a run failed, the first cause first: the models that were out of usage, then what stopped the one that came next. The hub reads "out of usage" in an
    answer as nobody's failure and waits for the reset; that is so only when the next model could not even begin."""
    said = (no_colours(err).strip() or no_colours(out).strip())[-400:]
    no_key = bool(busy) and isinstance(code, int) and bool(NO_KEY.search(said))
    now = f"{label} {'had no key' if no_key else 'ended with status ' + str(code) if isinstance(code, int) else code}: {said}"
    if not busy:
        return now
    return used_up(busy, ' is out of usage' if no_key else ' has nothing left') + '. Then ' + now
