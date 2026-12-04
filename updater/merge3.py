"""A three-way merge of text by lines, standard library only: what changed between `base` and `mine`, and between `base`
and `theirs`, both kept when they touch different lines. Where both changed the same lines differently the result holds
conflict markers (<<<<<<< yours, ||||||| original, =======, >>>>>>> update) and the merge is not clean."""
from difflib import SequenceMatcher

MINE, BASE, SPLIT, THEIRS = '<<<<<<< yours', '||||||| original', '=======', '>>>>>>> update'


def _sync_regions(base, mine, theirs):
    """Ranges of `base` that both sides kept unchanged: (base start, end, mine start, end, theirs start, end)."""
    a = SequenceMatcher(None, base, mine, autojunk=False).get_matching_blocks()
    b = SequenceMatcher(None, base, theirs, autojunk=False).get_matching_blocks()
    regions, ia, ib = [], 0, 0
    while ia < len(a) and ib < len(b):
        abase, amatch, alen = a[ia]
        bbase, bmatch, blen = b[ib]
        start, end = max(abase, bbase), min(abase + alen, bbase + blen)
        if start < end:
            regions.append((start, end, amatch + start - abase, amatch + end - abase,
                            bmatch + start - bbase, bmatch + end - bbase))
        if abase + alen < bbase + blen:
            ia += 1
        else:
            ib += 1
    regions.append((len(base), len(base), len(mine), len(mine), len(theirs), len(theirs)))
    return regions


def _lines(chunk):
    """Marker lines must start a line: end the chunk's last line if it has no newline."""
    if chunk and not chunk[-1].endswith(('\n', '\r')):
        return chunk[:-1] + [chunk[-1] + '\n']
    return chunk


def merge_lines(base, mine, theirs):
    """(merged lines, number of conflicting places) for three lists of lines that keep their line endings."""
    out, conflicts, iz, ia, ib = [], 0, 0, 0, 0
    for zmatch, zend, amatch, aend, bmatch, bend in _sync_regions(base, mine, theirs):
        a, b, z = mine[ia:amatch], theirs[ib:bmatch], base[iz:zmatch]
        if a or b:
            if a == b:
                out += a
            elif a == z:
                out += b
            elif b == z:
                out += a
            else:
                conflicts += 1
                out += [MINE + '\n', *_lines(a), BASE + '\n', *_lines(z), SPLIT + '\n', *_lines(b), THEIRS + '\n']
        out += mine[amatch:aend]
        iz, ia, ib = zend, aend, bend
    return out, conflicts


def merge(base, mine, theirs):
    """(merged text, number of conflicts) for three texts."""
    lines, conflicts = merge_lines(*(text.splitlines(True) for text in (base, mine, theirs)))
    return ''.join(lines), conflicts


def has_markers(text):
    """Whether a text still holds conflict markers from merge()."""
    return any(line.rstrip('\r\n') in (MINE, SPLIT, THEIRS) or line.startswith(BASE) for line in text.splitlines())


def as_text(data):
    """The UTF-8 text of `data`, or None for a binary file (a NUL byte or not UTF-8)."""
    if b'\0' in data:
        return None
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError:
        return None
