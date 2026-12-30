"""When did a Briefing story happen? Shared by generate.py (drops old stories before publishing) and
check_stale.py (flags any that reach the page).

Owner, 30 Dec 2026: the 30 Dec edition led with the SEC statement of 3 Dec and carried a 23 Nov IASB item,
because the builder filled quiet sections with older stories rather than leave them empty. A Briefing story
must now be no more than MAX_STORY_DAYS old; a section with nothing that recent says so instead.

No AI, no network. A story's date is the latest date in its headline and summary that is not in the future and
not only a comparison basis ("since 2 October"). Dates without a year take the year that puts them on or
before today (so "29 December" read on 2 January is last year's).
"""
import datetime
import re

MAX_STORY_DAYS = 7

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MON = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
_BASIS = re.compile(r"(?:since|from|versus|vs\.?|compared (?:with|to)|against|until|by|before)\s+(?:the\s+)?$", re.I)


def _mk(y, mo, d, today, had_year):
    try:
        if had_year:
            return datetime.date(y, mo, d)
        for yy in (today.year, today.year - 1):
            x = datetime.date(yy, mo, d)
            if x <= today + datetime.timedelta(days=1):
                return x
        return datetime.date(today.year, mo, d)
    except ValueError:
        return None


def dates_in(text, today):
    """Every development date in the text (basis and future dates left out)."""
    text = text or ""
    found = []
    for m in re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th)? " + _MON + r"(?:,? (\d{4}))?\b", text):
        found.append((m.start(), m.group(3), _MONTHS[m.group(2)[:3].lower()], int(m.group(1))))
    for m in re.finditer(r"\b" + _MON + r" (\d{1,2})\b(?:,? (\d{4}))?", text):
        found.append((m.start(), m.group(3), _MONTHS[m.group(1)[:3].lower()], int(m.group(2))))
    for m in re.finditer(r"\b(\d{4})-(\d{2})-(\d{2})\b", text):
        found.append((m.start(), m.group(1), int(m.group(2)), int(m.group(3))))
    out = []
    for start, y, mo, d in found:
        if _BASIS.search(text[max(0, start - 40):start]):
            continue
        x = _mk(int(y) if y else today.year, mo, d, today, bool(y))
        if x and x <= today + datetime.timedelta(days=1):
            out.append(x)
    return out


def story_date(headline, summary, today):
    """Latest development date of a story, or None when it states none."""
    ds = dates_in((headline or "") + ". " + (summary or ""), today)
    return max(ds) if ds else None


def is_old(headline, summary, today, max_days=MAX_STORY_DAYS):
    d = story_date(headline, summary, today)
    return d is not None and (today - d).days > max_days, d


if __name__ == "__main__":
    t = datetime.date(2026, 12, 30)
    assert story_date("", "On 3 December 2026 the SEC Chief Accountant said ...", t) == datetime.date(2026, 12, 3)
    assert story_date("", "SOFR at 4.22% on 28 Dec, up 31 bp since 4 Dec", t) == datetime.date(2026, 12, 28)
    assert story_date("", "Specialised services must end by 7 January 2027; adopted on 17 December", t) == datetime.date(2026, 12, 17)
    assert story_date("", "On 29 December the bank ...", datetime.date(2027, 1, 2)) == datetime.date(2026, 12, 29)
    assert is_old("", "On 23 November 2026 the IASB ...", t)[0]
    assert not is_old("", "On 29 December 2026 Standard Chartered ...", t)[0]
    assert story_date("No date here", "", t) is None
    print("story_dates selftest ok")
