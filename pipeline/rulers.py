"""Rulers: who reigned when, shown beside a thread's stories (stories/<city>/notes/rulers/*.md; app/city/rulers.js
does the same sums in the page, and tests/test_rulers.py checks the two agree).

A track is one list of rulers (monarchs; later prime ministers). Its note has one line for each ruler, in order:

    - William I: 1066–1087
    - Stephen: 1135–1154 (war with the Empress Matilda)          a bracketed note, shown with the name
    - Henry VI: 1422–1461, 1470–1471                              a reign in parts
    - Edward V: 1483                                              or 1483–1483: a reign within one year
    - (Commonwealth, no monarch): 1649–1660                       a time with no ruler
    - Charles III: 2022–                                          still reigning

A reign runs from its first year up to, not including, the year the next began, so a year belongs to the ruler
reigning at the start of it (1087: William II), except that a ruler who began in that year takes it (1483:
Richard III, not Edward IV, who reigned until April). Raises NoteError for a line it cannot read."""
import datetime
import re

DASH = "–"
SPAN = r"\d{3,4}(?:\s*[–-]\s*(?:\d{3,4})?)?"
LINE = re.compile(rf"^-\s+(.+?):\s+({SPAN}(?:\s*,\s*{SPAN})*)(?:\s+\(([^)]+)\))?$")
GAP = re.compile(r"^\((.+?),\s*no\s+[^)]+\)$")
PLAIN_YEAR = re.compile(r"^(?:c\.\s*)?\d{3,4}$")


class RulersError(ValueError):
    pass


def span_of(text):
    """'1066–1087' -> [1066, 1087]; '2022–' -> [2022, None] (open); '1483' -> [1483, 1483]."""
    m = re.fullmatch(r"(\d{3,4})(?:\s*([–-])\s*(\d{3,4})?)?", text.strip())
    a = int(m[1])
    return [a, int(m[3]) if m[3] else (None if m[2] else a)]


def parse_list(body, name):
    """The track's list from its note's body: [{name, spans, note?, gap?}]. Raises NoteError-like RulersError (the
    caller names the note) for a line it cannot read, spans out of order, or two rulers reigning together."""
    out = []
    for n, raw in enumerate(body.splitlines(), 1):
        line = raw.strip()
        if not line.startswith("- "):       # (the note's own words, and its footnotes)
            continue
        m = LINE.match(line)
        if not m:
            raise RulersError(f"{name}: '{line[:60]}' is not a ruler: '- Name: 1066–1087', or '- Name: 1461–1470, 1471–1483'")
        who, spans, note = m[1].strip(), [span_of(s) for s in m[2].split(",")], m[3]
        entry = {"name": who, "spans": spans}
        if g := GAP.match(who):
            entry["name"], entry["gap"] = g[1].strip(), True
        if note:
            entry["note"] = note.strip()
        for i, (a, b) in enumerate(spans):
            if b is not None and b < a:
                raise RulersError(f"{name}: {who}: {a}{DASH}{b} ends before it starts")
            if b is None and i < len(spans) - 1:
                raise RulersError(f"{name}: {who}: only the last part of a reign can be open ({a}{DASH})")
            if i and spans[i - 1][1] > a:
                raise RulersError(f"{name}: {who}: its parts are out of order")
        if out and spans[0][0] < out[-1]["spans"][0][0]:
            raise RulersError(f"{name}: {who} comes before {out[-1]['name']} but began later: list rulers in order")
        for o in out:
            for a, b in spans:
                for c, d in o["spans"]:
                    if overlap(a, b, c, d):
                        raise RulersError(f"{name}: {who} {a}{DASH}{b or ''} overlaps {o['name']} {c}{DASH}{d or ''}: "
                                          f"only one ruler may reign at a time (a reign in parts may fit round another's)")
        out.append(entry)
    if not out:
        raise RulersError(f"{name}: no rulers listed")
    return out


def overlap(a, b, c, d):
    """Do the reigns [a, b) and [c, d) share a year? None is open. A reign within one year (a == b) is that year's
    start only: it overlaps another only if that began before it and ended after it."""
    inf = 10 ** 9
    b, d = inf if b is None else b, inf if d is None else d
    if a == b:
        return c < a < d
    if c == d:
        return a < c < b
    return a < d and c < b


def now_year():
    return datetime.date.today().year


def ruler_of(lst, y, now=None):
    """The index in the list of the ruler of year y, or None. A ruler who began that year takes it (the last one
    listed, if several); else the one whose reign covers it (an open reign to the end of this year)."""
    end = (now or now_year()) + 1
    began = [i for i, r in enumerate(lst) if any(a == y for a, _ in r["spans"])]
    if began:
        return began[-1]
    for i, r in enumerate(lst):
        if any(a <= y < (end if b is None else b) for a, b in r["spans"]):
            return i
    return None


def spans_text(r):
    """'1461–1470, 1471–1483'; a year alone '1483'; still reigning '2022–'."""
    return ", ".join(f"{a}" if a == b else f"{a}{DASH}{b if b is not None else ''}" for a, b in r["spans"])


def card_year(date, y):
    """The year a story is placed at, or None when it is not a plain year: its date as the list shows it ('' when
    it has none) must be a year (c. 1200 is), not a century, a decade or a span; the thread's own year y (the
    build's, finite or None) comes first."""
    d = (date or "").strip()
    if d and not PLAIN_YEAR.match(d):
        return None
    if isinstance(y, (int, float)) and y == y and abs(y) != float("inf"):
        return int(y)
    m = re.search(r"\d{3,4}", d)
    return int(m[0]) if m else None


def title_years(title):
    """The years a chapter's title ends with ('The Civil War, 1642–1651' -> (1642, 1651)), or None (BC years too)."""
    m = re.match(r"^(.*),\s+([^,]*\d[^,]*)$", title or "")
    if not m or "BC" in m[2]:
        return None
    ys = [int(x) for x in re.findall(r"\b\d{3,4}\b", m[2])]
    return (min(ys), max(ys)) if ys else None


def group(lst, years, title=None, now=None):
    """The chapter's stories (years: one for each, in the order listed: a year, or None for one with no plain year)
    as rows, or None when none has a ruler:
        {"ruler": i, "cards": [..]}     a ruler's stories (i in lst; a gap is a pale row)
        {"rulers": [i, ..]}             rulers with no story, between two rows, or before the first or after the last
                                        when they reigned in the years the chapter covers
        {"cards": [..]}                 stories with no plain year, where they come
    Consecutive stories of one ruler are one row; one with no year splits it."""
    who = [None if y is None else ruler_of(lst, y, now) for y in years]
    if all(w is None for w in who):
        return None
    ys = [y for y, w in zip(years, who) if w is not None]
    lo, hi = min(ys), max(ys)
    if t := title_years(title):
        lo, hi = min(lo, t[0]), max(hi, t[1])
    end = (now or now_year()) + 1
    reigned = lambda r: any(a <= hi and lo < (end if b is None else max(b, a + 1)) for a, b in r["spans"])  # noqa: E731
    rows, last = [], None
    for k, w in enumerate(who):
        if w is None:
            if rows and "ruler" not in rows[-1] and "cards" in rows[-1]:
                rows[-1]["cards"].append(k)
            else:
                rows.append({"cards": [k]})
        elif rows and rows[-1].get("ruler") == w:
            rows[-1]["cards"].append(k)
        else:
            # rulers passed over since the last row; before the first, only those who reigned in the chapter's years
            skipped = [i for i in range(w) if reigned(lst[i])] if last is None else list(range(last + 1, w))
            if skipped:
                rows.append({"rulers": skipped})
            rows.append({"ruler": w, "cards": [k]})
            last = w
    after = [i for i in range(last + 1, len(lst)) if reigned(lst[i])]
    if after:
        rows.append({"rulers": after})
    return rows
