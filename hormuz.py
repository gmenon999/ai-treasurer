"""Daily refresh of the Markets "Crude oil and the Strait of Hormuz" chart (data/markets_extra.json, "hormuz" block).

Owner instruction, 29 Nov 2026: check for changes every day; if there is nothing new, leave the chart exactly as it is.
Applies to desktop and phones (both read the same data file).

What it does
  1. Asks the research model, with web search, for Brent prices tied to Hormuz news and for changes in the
     strait's status dated AFTER the last item already on the chart (and not after today).
  2. Checks every candidate locally (dates, price range, source link, no duplicates, house wording).
  3. Reads each source page and keeps an item only if the page itself shows it: the price figure must appear
     on the page, and an independent checker model must confirm a status event from the page text.
  4. Writes the file only when at least one item survives. Otherwise the file is not touched.

Never fails the daily briefing: the workflow runs it with continue-on-error, and any error leaves the file as it was.
Run by hand:  python hormuz.py            (needs OPENROUTER_API_KEY)
              python hormuz.py --dry-run  (prints what it would add; writes nothing)
"""
import os, re, sys, json, datetime, argparse

import generate as g

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "data", "markets_extra.json")
KINDS = ("war", "open", "closed")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def today():
    return (datetime.datetime.utcnow() + datetime.timedelta(hours=g.TZ_OFFSET)).date()


def pdate(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def clean(t):
    """House wording: no dashes or hyphens in visible copy, Treasury with a capital T, single spaces."""
    t = str(t or "").replace("—", ", ").replace("–", ", ").replace(" - ", ", ")
    t = re.sub(r"\b([Rr]e)-(?=[a-z])", r"\1", t)  # re-open -> reopen
    t = re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", " ", t)
    t = re.sub(r"\btreasury\b", "Treasury", t)
    return re.sub(r"\s+,", ",", re.sub(r"\s+", " ", t)).strip(" ,")


def prompt(h, last, now):
    known = "\n".join("- %s: %s" % (e["d"], e["t"]) for e in h["events"][-4:])
    prices = "\n".join("- %s: Brent %s" % (p["d"], p["v"]) for p in h["points"][-4:])
    return f"""You update a chart of Brent crude against the status of the Strait of Hormuz for Treasury and Finance readers.
Today is {now.isoformat()}. The chart already covers events up to {last.isoformat()}. Latest items already on it:
{known}
{prices}

Search the news for what happened AFTER {last.isoformat()} and up to {now.isoformat()} only:
(a) Brent crude prices that a reputable publisher explicitly links to Strait of Hormuz developments, at most 3, choosing
    the most significant moves (new highs or lows, big daily moves, status changes). Use the settle or the figure the
    article states, exactly as written.
(b) Changes or major developments in the strait's status (closed, reopened, disrupted, formal offers or deals to reopen),
    at most 3.
Write labels and event text in plain English without hyphens or dashes.
Rules: every item needs the exact article URL (not a homepage or a live page) from a named publisher; the date is the
date the event or price happened. No forecasts, no opinions, nothing dated on or before {last.isoformat()}.
status_now is the strait's status today as the latest reports describe it: "closed" (closed, blockaded or effectively
shut), "open", or "unknown".
If nothing new and significant happened, return empty lists. Returning nothing is correct and expected on quiet days.

Return JSON only:
{{"points":[{{"d":"YYYY-MM-DD","v":95.44,"approx":false,"label":"short label, under 9 words","src":{{"name":"Publisher","url":"https://..."}}}}],
 "events":[{{"d":"YYYY-MM-DD","t":"what happened, under 16 words","kind":"closed|open|war","src":{{"name":"Publisher","url":"https://..."}}}}],
 "status_now":"closed|open|unknown"}}"""


def check_points(cands, last, now, have):
    out = []
    for p in cands or []:
        d, v, src = pdate(p.get("d")), p.get("v"), p.get("src") or {}
        try:
            v = round(float(v), 2)
        except (TypeError, ValueError):
            continue
        url = str(src.get("url") or "")
        if not d or d <= last or d > now or d in have or not (30 <= v <= 250) or not url.startswith("https://"):
            continue
        text = g._page_text(url)
        figs = {("%.2f" % v), ("%g" % v), ("%d" % round(v))}
        if not text or not any(f in text for f in figs):
            print("hormuz: dropped price %s %s (figure not found on %s)" % (d, v, url))
            continue
        out.append({"d": d.isoformat(), "v": v, **({"approx": True} if p.get("approx") else {}),
                    "label": clean(p.get("label"))[:80] or ("$%.2f" % v),
                    "src": {"name": clean(src.get("name"))[:60] or "Source", "url": url}})
        have.add(d)
    return out


def check_events(cands, last, now, have):
    keep = []
    for e in cands or []:
        d, src = pdate(e.get("d")), e.get("src") or {}
        url, kind, t = str(src.get("url") or ""), str(e.get("kind") or "").lower(), clean(e.get("t"))
        if not d or d <= last or d > now or (d, t) in have or kind not in KINDS or not t or not url.startswith("https://"):
            continue
        text = g._page_text(url)
        if len(text) < 600:
            print("hormuz: dropped event %s (source unreadable: %s)" % (d, url))
            continue
        keep.append(({"d": d.isoformat(), "t": t[:140], "kind": kind,
                      "src": {"name": clean(src.get("name"))[:60] or "Source", "url": url}}, text))
    if not keep:
        return []
    rows = "\n\n".join("ITEM %d: on %s, %s\nSOURCE TEXT: %s" % (i, it["d"], it["t"], text[:6000]) for i, (it, text) in enumerate(keep))
    ask = ("For each ITEM, answer whether the SOURCE TEXT itself clearly supports the statement and its date. "
           "Be strict: if the text does not say it, answer false.\n\n" + rows +
           '\n\nReturn JSON only: {"ok":[true or false for each item, in order]}')
    try:
        ok = g._json(g._ask(ask, g.CHECK_MODEL, max_tokens=800, search=False), "hormuz check").get("ok") or []
    except Exception as exc:  # noqa
        print("hormuz: checker failed (%s); no events added" % exc)
        return []
    out = []
    for i, (it, _) in enumerate(keep):
        if i < len(ok) and ok[i] is True:
            out.append(it)
        else:
            print("hormuz: dropped event %s (checker could not confirm)" % it["d"])
    return out


def update_bands(h, new_events, status_now, now):
    """Closed/open shading: a status change starts a new band; otherwise the current band runs to today."""
    bands = h.setdefault("bands", [])
    for e in sorted(new_events, key=lambda x: x["d"]):
        state = "closed" if e["kind"] in ("closed", "war") else "open"
        if bands and bands[-1]["state"] != state and e["d"] > bands[-1]["from"]:
            bands[-1]["to"] = e["d"]
            bands.append({"from": e["d"], "to": e["d"], "state": state})
    if bands:
        # A status change is drawn only from a confirmed, dated event above, never from status_now alone.
        bands[-1]["to"] = max(bands[-1]["to"], now.isoformat())


def title_for(h):
    p = max(h["points"], key=lambda x: x["d"])
    d = pdate(p["d"])
    return ("Crude has followed Hormuz headlines: about $72 before the war, under $75 at the June reopening, about $%d on %d %s"
            % (round(p["v"]), d.day, MONTHS[d.month - 1]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    with open(PATH, encoding="utf-8") as f:
        data = json.load(f)
    h = data["hormuz"]
    now = today()
    last = max([pdate(p["d"]) for p in h["points"]] + [pdate(e["d"]) for e in h["events"]])
    if last >= now:
        print("hormuz: chart already covers today; nothing to do")
        return
    try:
        res = g._json(g._ask(prompt(h, last, now), g.RESEARCH_MODEL, max_tokens=4000, search=True), "hormuz research")
    except Exception as exc:  # noqa
        print("hormuz: research failed (%s); chart left as it is" % exc)
        return
    pts = check_points(res.get("points"), last, now, {pdate(p["d"]) for p in h["points"]})
    evs = check_events(res.get("events"), last, now, {(pdate(e["d"]), e["t"]) for e in h["events"]})
    if not pts and not evs:
        print("hormuz: no verified changes since %s; chart left as it is" % last)
        return
    print("hormuz: adding %d price point(s) and %d event(s)" % (len(pts), len(evs)))
    for x in pts + evs:
        print("  ", json.dumps(x))
    if a.dry_run:
        return
    h["points"] = sorted(h["points"] + pts, key=lambda x: x["d"])
    h["events"] = sorted(h["events"] + evs, key=lambda x: x["d"])
    update_bands(h, evs, str(res.get("status_now") or "").lower(), now)
    if pts:
        h["title"] = title_for(h)
    h["asof"] = now.isoformat()
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("hormuz: chart updated; est. cost so far $%.3f" % g.COST["usd"])


if __name__ == "__main__":
    main()
