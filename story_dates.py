"""When did a Briefing story happen? Shared by generate.py (drops old stories before publishing) and
check_stale.py (flags any that reach the page).

Owner, 30 Dec 2026: the 30 Dec edition led with the SEC statement of 3 Dec and carried a 23 Nov IASB item,
because the builder filled quiet sections with older stories rather than leave them empty. A Briefing story
must now be no more than MAX_STORY_DAYS old; a section with nothing that recent says so instead.

Second rule (owner, 30 Dec 2026, later the same day): every story must have a date. check_item() takes it from the
source link, then the source page, then the date given by the research; a story with none, or with any of them more
than MAX_STORY_DAYS old, is dropped. Vendor marketing pages are not news.

A story's date in its text is the latest date in its headline and summary that is not in the future and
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


def _iso(t):
    m = re.match(r"\s*(\d{4})-(\d{2})-(\d{2})", str(t or ""))
    try:
        return datetime.date(*map(int, m.groups())) if m else None
    except ValueError:
        return None


def url_date(url, today):
    """Date shown in a link (/2026/12/29/, 2026-12-29, 14-december-2026, SEC speeches ending 120726), or None."""
    u = (url or "").split("?")[0].split("#")[0].lower()
    out = None
    for pat in (r"/(20\d\d)/(\d{1,2})/(\d{1,2})(?:/|$)", r"(?<!\d)(20\d\d)-(\d{2})-(\d{2})(?!\d)"):
        m = re.search(pat, u)
        if m and not out:
            out = _iso("%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3))))
    m = re.search(r"(?<!\d)(\d{1,2})-([a-z]{3,9})-(20\d\d)(?!\d)", u)
    if m and not out and m.group(2)[:3] in _MONTHS:
        out = _iso("%s-%02d-%02d" % (m.group(3), _MONTHS[m.group(2)[:3]], int(m.group(1))))
    m = re.search(r"sec\.gov/.*-(\d{2})(\d{2})(\d{2})$", u.rstrip("/"))
    if m and not out:
        out = _iso("20%s-%s-%s" % (m.group(3), m.group(1), m.group(2)))
    return out if out and out <= today else None


_PAGE = [r'"datePublished"\s*:\s*"(\d{4}-\d\d-\d\d)',
         r'(?:article:published_time|datePublished|dcterms\.date|parsely-pub-date)["\'][^>]*content=["\'](\d{4}-\d\d-\d\d)',
         r'content=["\'](\d{4}-\d\d-\d\d)[^>]*(?:article:published_time|datePublished)',
         r'<time[^>]*datetime=["\']?(\d{4}-\d\d-\d\d)']  # last resort: government press pages carry only this


def html_date(page, today):
    """Publication date stated in a page's own metadata, or None."""
    for pat in _PAGE:
        m = re.search(pat, page or "")
        d = _iso(m.group(1)) if m else None
        if d and d <= today:
            return d
    return None


_OFFICIAL = re.compile(r"^https?://[^/]*(?:\.gov|\.gov\.[a-z]{2}|europa\.eu|bankofengland\.co\.uk|bis\.org|ifrs\.org|imf\.org)(?:/|$)", re.I)
_MARKETING = re.compile(r"/blogs?/|white-?paper|/static-assets/|/glossary/|/learn/|/guides?/|case-stud|/product[s-]?/", re.I)


def is_marketing(url):
    return bool(_MARKETING.search(url or "")) and not _OFFICIAL.search(url or "")


def is_index(url):
    """A home, section or digest page (.../insights/, .../latest): it lists many stories, so it cannot confirm one."""
    m = re.match(r"https?://[^/?#]+([^?#]*)(\?.+)?", url or "")
    if not m or m.group(2):
        return False
    if re.search(r"/20\d\d/\d", m.group(1)):
        return False  # dated article link
    last = m.group(1).rstrip("/").rsplit("/", 1)[-1]
    return not re.search(r"\d|_|\.|-.*-", last)


def page_date(urls, today, fetch=None):
    """First date shown by the links or, failing that, by the pages themselves. None if neither shows one."""
    for u in urls:
        d = url_date(u, today) or (html_date(fetch(u), today) if fetch else None)
        if d:
            return d
    return None


def check_item(it, today, fetch=None, max_days=MAX_STORY_DAYS):
    """(reason to drop or None, date). fetch(url) returns a page's HTML or ''."""
    urls = [x.get("url") for x in it.get("sources") or [] if x.get("url")]
    if urls and all(is_marketing(u) for u in urls):
        return "vendor marketing or explainer page", None
    if urls and all(is_index(u) for u in urls):
        return "source is a list or digest page", None
    seen = page_date(urls, today, fetch)
    said = _iso(it.get("date"))
    if said and said > today:
        said = None
    text = story_date(it.get("headline", ""), it.get("summary", ""), today)
    known = [d for d in (seen, said, text) if d]
    if not known:
        return "no date", None
    d = min(known)
    if (today - d).days > max_days:
        return "dated %s, over %d days old" % (d.isoformat(), max_days), d
    return None, d


if __name__ == "__main__":
    t = datetime.date(2026, 12, 30)
    assert story_date("", "On 3 December 2026 the SEC Chief Accountant said ...", t) == datetime.date(2026, 12, 3)
    assert story_date("", "SOFR at 4.22% on 28 Dec, up 31 bp since 4 Dec", t) == datetime.date(2026, 12, 28)
    assert story_date("", "Specialised services must end by 7 January 2027; adopted on 17 December", t) == datetime.date(2026, 12, 17)
    assert story_date("", "On 29 December the bank ...", datetime.date(2027, 1, 2)) == datetime.date(2026, 12, 29)
    assert is_old("", "On 23 November 2026 the IASB ...", t)[0]
    assert not is_old("", "On 29 December 2026 Standard Chartered ...", t)[0]
    assert story_date("No date here", "", t) is None
    assert url_date("https://www.sec.gov/newsroom/speeches-statements/hohl-statement-aicpa-conference-120726", t) == datetime.date(2026, 12, 7)
    assert url_date("https://fortune.com/2026/12/14/x", t) == datetime.date(2026, 12, 14)
    assert url_date("https://x.com/article/briefing---14-december-2026", t) == datetime.date(2026, 12, 14)
    assert url_date("https://x.com/article/2026-12-29/", t) == datetime.date(2026, 12, 29)
    assert html_date('{"datePublished":"2026-11-17T10:00Z"}', t) == datetime.date(2026, 11, 17)
    def _i(u, d="", s=""):
        return {"headline": "h", "summary": s, "date": d, "sources": [{"url": u}]}
    assert check_item(_i("https://x.com/a1"), t)[0] == "no date"
    assert check_item(_i("https://fortune.com/2026/12/14/x", "2026-12-29"), t)[0]            # the link beats the claimed date
    assert check_item(_i("https://x.com/a1", "2026-12-29"), t, lambda u: '"datePublished":"2026-12-03"')[0]
    assert check_item(_i("https://x.com/2026/12/29/a", "", "On 3 December 2026 the SEC ..."), t)[0]  # new recap of an old event
    assert check_item(_i("https://x.com/2026/12/29/a"), t) == (None, datetime.date(2026, 12, 29))
    assert check_item(_i("https://vendor.com/blog/why-tms", "2026-12-29"), t)[0]
    assert check_item(_i("https://www.fdic.gov/blog/new-bank-rule", "2026-12-29"), t)[0] is None
    assert check_item(_i("https://x.com/a1", "2026-12-31"), t)[0] == "no date"  # a future date is not a date
    assert is_index("https://clearingpost.com/insights/") and is_index("https://www.risk.net/latest") and is_index("https://x.com")
    assert not any(is_index(u) for u in ("https://home.treasury.gov/news/press-releases/sb0721", "https://x.com/2026/12/29/a-b-c", "https://x.com/show?id=4"))
    print("story_dates selftest ok")
