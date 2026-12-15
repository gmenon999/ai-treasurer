"""Official headlines (central banks, regulators, statistics offices) for the Markets news strip (data/news_ticker.json). No AI, no paid service.
Headlines are copied exactly as the source published them, with its date and link. QCB has no known feed,
so rate decisions and daily moves are worded here from the figures on the Markets page ("own": true). Run: python news_ticker.py [output path]"""
import sys, os, re, json, datetime, html
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
import requests
from urllib.parse import urljoin
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "data", "news_ticker.json")
UA = {"User-Agent": "Mozilla/5.0 (compatible; TheAITreasurer/1.0; +https://theaitreasurer.com)"}
DAYS, FRESH, PER_SOURCE, TOTAL = 14, 7, 2, 12  # older than FRESH days only fills the strip when fewer than 6 are newer
# (source, feed, allowed link hosts, keep only titles matching, drop titles matching)
# Reuse terms checked 15 Dec 2026 (claude/council-review-news-strip-2026-12-15.md). Left out on purpose: Bank of England,
# Bank of Japan and FSB (commercial use restricted), RBI (links to inner pages need permission), ECB speeches and papers
# (documents carrying an author's name need permission).
FEEDS = [
    ("US Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml", "federalreserve.gov", None,
     r"enforcement|former employee|approval of application|college fed|appraisal|truth in lending|termination|appoint"),
    ("European Central Bank", "https://www.ecb.europa.eu/rss/press.html", "ecb.europa.eu", None, r"banknote|appoint|hearing|interview"),
    ("Bank for International Settlements", "https://www.bis.org/doclist/all_pressrels.rss", "bis.org", None, r"appoint"),
    ("US Bureau of Economic Analysis", "https://apps.bea.gov/rss/rss.xml", "bea.gov", r"^gdp, |^gdp \(|international trade in goods|personal income and outlays", r"by county|by state"),
    ("UK Office for National Statistics", "https://www.ons.gov.uk/releasecalendar?rss", "ons.gov.uk", r"gdp monthly|consumer price inflation|labour market overview|gdp first|gdp quarterly", r"time series"),
    ("US Energy Information Administration", "https://www.eia.gov/rss/press_rss.xml", "eia.gov", r"oil|price", None),
]
BLOCK = re.compile(r"qatar|woqod", re.I)  # feed items naming Qatar are never shown automatically


def feed(src, url, host, keep, drop, today):
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    out = []
    for it in [e for e in ET.fromstring(r.content).iter() if e.tag.split("}")[-1] == "item"]:
        t = re.sub(r"\s+", " ", html.unescape(it.findtext("{*}title") or "")).strip()
        link = urljoin("https://www.%s/" % host, (it.findtext("{*}link") or "").strip())
        link = re.sub(r"^http://", "https://", link)
        raw = next((c.text for c in it if c.tag.split("}")[-1] in ("pubDate", "date") and c.text), "").strip()
        try:
            d = datetime.date.fromisoformat(raw[:10]) if re.match(r"\d{4}-", raw) else parsedate_to_datetime(raw.replace(" Z", " +0000")).date()
        except (TypeError, ValueError):
            continue
        h = re.match(r"https://([^/]+)/", link)
        if src == "European Central Bank" and "/press/pr/" not in re.sub(r"(?<!:)//", "/", link):
            continue  # press releases only
        if not t or not h or not (h.group(1) == host or h.group(1).endswith("." + host)):
            continue
        if not 0 <= (today - d).days <= DAYS or BLOCK.search(t) or (drop and re.search(drop, t, re.I)) or (keep and not re.search(keep, t, re.I)):
            continue
        out.append({"source": src, "title": t, "url": re.sub(r"(?<!:)//", "/", link), "date": d.isoformat()})
    out.sort(key=lambda x: x["date"], reverse=True)
    return out[:PER_SOURCE]


def load(name):
    return json.load(open(os.path.join(HERE, "data", name), encoding="utf-8"))


def own(today):
    """Lines worded here from the site's own dated figures: rate decisions (14 days) and the latest daily moves (4 days)."""
    out, m = [], load("markets.json")
    def add(src, title, url, d, days):
        if url and d and 0 <= (today - datetime.date.fromisoformat(d)).days <= days:
            out.append({"source": src, "title": title, "url": url, "date": d, "own": True})
    names = {"qcb": "Qatar Central Bank", "rbi": "Reserve Bank of India", "boe": "Bank of England", "ecb": "European Central Bank"}
    for r in m["policy"]:
        bp = r.get("change_bp")
        if r["id"] not in names or r.get("stale") or bp is None:
            continue
        parts = [x.strip(" %") for x in r["value"].split("/")]
        rate = parts[1] if r["id"] == "qcb" and len(parts) == 3 else parts[0]
        what = {"qcb": "Repo rate", "rbi": "Repo rate", "boe": "Bank Rate", "ecb": "Deposit rate"}[r["id"]]
        move = "raised %d bp to" % bp if bp > 0 else "cut %d bp to" % -bp if bp < 0 else "held at"
        add(names[r["id"]], "%s %s %s%%" % (what, move, rate), r["source_url"], r.get("since"), DAYS)
    by = {r["id"]: r for r in m["money"] + m["fx"]}
    r = by.get("ust10y")
    if r and not r.get("stale") and r.get("change_bp") is not None:
        bp = r["change_bp"]
        add("Rates", "US Treasury 10 year yield %s %s" % ("unchanged at" if bp == 0 else "%s %d bp to" % ("up" if bp > 0 else "down", abs(bp)), r["value"]), r["source_url"], r["asof"], 4)
    for k, dp in (("eurusd", 4), ("usdinr", 2)):
        r = by.get(k)
        if r and not r.get("stale") and r.get("change_pct") is not None:
            c = r["change_pct"]
            add("Currencies", "%s %s %s" % (r["name"], "unchanged at" if c == 0 else "%s %.2f%% to" % ("up" if c > 0 else "down", abs(c)), r["value"]), r["source_url"], r["asof"], 4)
    q = load("qatar_equities.json")
    c = q["day_change_pct"]
    add("Qatar equities", "QE index closes %s at %s" % ("unchanged" if c == 0 else "%s %.2f%%" % ("up" if c > 0 else "down", abs(c)), format(q["close"], ",.2f")), q["sources"][0]["url"], q["asof"], 4)
    return out


def main():
    now = datetime.datetime.now(datetime.timezone.utc)
    items, errors = own(now.date()), []
    try:
        old = json.load(open(OUT, encoding="utf-8"))
    except Exception:
        old = {}
    for f in FEEDS:
        try:
            got = feed(*f, now.date())
        except Exception as e:  # one feed down: keep its earlier items while they are in date
            errors.append("%s: %s" % (f[0], type(e).__name__))
            got = [i for i in old.get("items", []) if i["source"] == f[0] and not i.get('own')
                   and (now.date() - datetime.date.fromisoformat(i["date"])).days <= DAYS]
        items += got
    items.sort(key=lambda x: x["date"], reverse=True)
    new = [i for i in items if (now.date() - datetime.date.fromisoformat(i["date"])).days <= FRESH]
    items = new if len(new) >= 6 else items
    doc = {"checked_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "items": items[:TOTAL], "errors": errors}
    json.dump(doc, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for i in doc["items"]:
        print(i["date"], i["source"], i["title"], i["url"])
    print("errors:", errors)


if __name__ == "__main__":
    main()
