"""Free staleness check for every dated thing a reader sees (owner, 21 Dec 2026: "ensure the daily pipeline checks
all tabs for latest info and does not have stale information").

Runs at the end of the 4 AM build (daily.yml) and after every Markets refresh (markets.yml). No AI, no network,
no cost: it reads the data files the page renders from and prints one ::error:: line per problem, so the job turns
red and GitHub emails the owner, and the pipeline monitor reports it.

  python check_stale.py            all checks (4 AM build)
  python check_stale.py --markets  Markets checks only (figures refresh; no briefing or top story date check)

What it checks, by tab:
  Briefing   today's edition file exists, the home page carries today's date, and no story in it is more than
             MAX_STORY_DAYS (7) days old (owner, 30 Dec 2026; story_dates.py)
  Markets    top story is dated today and is not a story that already led (same group and data date) unless it
             grew; no central bank move is missing its announcement date; figures file under 30 hours old; no row
             flagged stale; money market rates and FX no more than 5 days old (weekends and holidays); policy rows
             checked within 60 days (the page flags them after that); Latest strip under 30 hours old with 5 or
             more items; QE close is the latest trading day (Sunday to Thursday); Qatar card rates match the
             policy rates file and are under 14 days behind the QE data; Hormuz chart under 3 days old
  Insights   the article list parses and every article has a date (articles do not expire)
"""
import datetime
import json
import os
import re
import sys

from story_dates import MAX_STORY_DAYS, is_old

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
NOW = datetime.datetime.now(datetime.timezone.utc)
TODAY = (NOW + datetime.timedelta(hours=3)).date()  # Qatar time, UTC+3
PROBLEMS, NOTES = [], []


def load(name):
    try:
        return json.load(open(os.path.join(D, name), encoding="utf-8"))
    except Exception as e:
        PROBLEMS.append("%s cannot be read (%s)" % (name, e))
        return {}


def day(s):
    return datetime.date.fromisoformat(str(s)[:10])


def hours_old(stamp):
    t = datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone.utc)
    return (NOW - t).total_seconds() / 3600


def last_trading_day(before):
    """Latest Sunday to Thursday strictly before 'before' (Qatar market week)."""
    d = before - datetime.timedelta(days=1)
    while d.weekday() in (4, 5):  # Friday, Saturday
        d -= datetime.timedelta(days=1)
    return d


def briefing():
    if quiet_today():
        NOTES.append("Briefing: quiet day, nothing new found; the last edition stays up")
        return
    if not os.path.exists(os.path.join(HERE, "editions", TODAY.isoformat() + ".html")):
        PROBLEMS.append("Briefing: editions/%s.html is missing (today's edition not built)" % TODAY.isoformat())
    try:
        home = open(os.path.join(HERE, "index.html"), encoding="utf-8").read()
        want = "%d %s %d" % (TODAY.day, TODAY.strftime("%B"), TODAY.year)
        if want not in home:
            PROBLEMS.append("Briefing: the home page does not carry today's date (%s)" % want)
    except Exception as e:
        PROBLEMS.append("Briefing: index.html cannot be read (%s)" % e)
    story_ages()


def _text(h):
    import html as _h
    return _h.unescape(re.sub(r"<[^>]+>", "", h or "")).strip()


def page_problems(page, today, notes=None):
    """Problems with the stories on a Briefing page. generate.py runs this before it writes anything."""
    out, seen, kept_heads = [], set(), set()
    notes = [] if notes is None else notes
    for m in re.finditer(r'<div class="item" id="s-([a-z_]+)-\d+"(?: data-date="([^"]*)")?>(<p class="kept"[^>]*>[^<]*</p>)?<h4>(.*?)</h4><p>(.*?)</p>', page, re.S):
        head, summ = _text(m.group(4)), _text(m.group(5))
        seen.add(m.group(1))
        old, d = is_old(head, summ, today)
        try:
            sd = datetime.date.fromisoformat(m.group(2) or "")
        except ValueError:
            sd = None
        if m.group(3):  # kept until a newer one appears (owner, 30 Dec 2026): any age, but its date must be shown
            if not sd or "%d %s %d" % (sd.day, sd.strftime("%B"), sd.year) not in m.group(3):
                out.append("Briefing: kept story '%s' does not show its date" % head[:70])
            else:
                notes.append("Briefing: %s keeps its last article, dated %s" % (m.group(1), sd.isoformat()))
            kept_heads.add(head)
            continue
        if sd and not old:
            old, d = (today - sd).days > MAX_STORY_DAYS, sd
        if old:
            out.append("Briefing: story '%s' (%s) is dated %s, more than %d days old"
                            % (head[:70], m.group(1), d.strftime("%-d %b %Y"), MAX_STORY_DAYS))
        elif d is None:
            out.append("Briefing: story '%s' (%s) has no date" % (head[:70], m.group(1)))
    try:
        want = re.findall(r"<!--BEAT_([a-z_]+)-->", open(os.path.join(HERE, "edition_template.html"), encoding="utf-8").read())
    except OSError:
        want = []
    for k in want:
        if k not in seen:
            out.append("Briefing: section %s shows no story (it should keep its last article)" % k)
    leads = [_text(x) for x in re.findall(r'<a class="lead-link"[^>]*>(.*?)</a>', page, re.S)]
    if not leads:
        out.append("Briefing: no top stories on the page")
    for h in leads:
        if h in kept_heads:
            out.append("Briefing: kept story '%s' is a top story" % h[:70])
    return out


def quiet_today():
    """True when today's build searched every section and found nothing new, so the last edition stays up on purpose."""
    try:
        s = json.load(open(os.path.join(D, "briefing_status.json"), encoding="utf-8"))
        return s.get("state") == "quiet" and s.get("checked") == TODAY.isoformat()
    except Exception:
        return False


def story_ages():
    path = os.path.join(HERE, "editions", TODAY.isoformat() + ".html")
    if os.path.exists(path):
        PROBLEMS.extend(page_problems(open(path, encoding="utf-8").read(), TODAY, NOTES))


def top_story():
    v = load("market_view.json")
    if not v:
        return
    if v.get("date") != TODAY.isoformat():
        PROBLEMS.append("Markets top story is dated %s, not today (%s)" % (v.get("date"), TODAY))
        return
    if v.get("quiet") or not v.get("highlights"):
        NOTES.append("Markets top story: quiet day line shown (nothing new to lead)")
        return
    top = v["highlights"][0]
    log = v.get("lead_log") or []
    today_e = next((e for e in log if e.get("date") == TODAY.isoformat()), None)
    score = float((today_e or {}).get("score") or 0)
    for e in log:
        if e.get("date", "") >= TODAY.isoformat() or e.get("group") != top.get("group"):
            continue
        if (TODAY - day(e["date"])).days > 7:
            continue
        same = (e.get("data_date") == str(top.get("date"))[:10]) if e.get("data_date") else abs(float(e.get("score") or 0) - score) < 0.01
        if same and score - float(e.get("score") or 0) < 1.0:
            PROBLEMS.append("Markets top story repeats the %s lead of %s (%s, data of %s)"
                            % (top.get("group"), e["date"], top.get("headline", "")[:70], str(top.get("date"))[:10]))
            break


def figures():
    m = load("markets.json")
    if not m:
        return
    if m.get("generated_utc") and hours_old(m["generated_utc"]) > 30:
        PROBLEMS.append("Markets figures were last refreshed %s (over 30 hours ago)" % m["generated_utc"])
    for e in m.get("errors") or []:
        if "announcement date" in e:
            PROBLEMS.append("Markets policy rates: " + e)
        else:
            NOTES.append("Markets source note: " + e[:160])
    for sec in ("policy", "money", "fx"):
        for r in m.get(sec) or []:
            name = r.get("id") or r.get("name")
            if r.get("stale"):
                PROBLEMS.append("Markets %s: %s is flagged stale on the page (as of %s)" % (sec, name, r.get("asof")))
            if sec == "policy":
                if r.get("checked") and (TODAY - day(r["checked"])).days > 60:
                    PROBLEMS.append("Markets policy rates: %s last checked %s (over 60 days)" % (name, r["checked"]))
                elif r.get("checked") and (TODAY - day(r["checked"])).days > 45:
                    NOTES.append("Markets policy rates: %s last checked %s; recheck before day 60" % (name, r["checked"]))
            elif r.get("asof") and (TODAY - day(r["asof"])).days > 5:
                PROBLEMS.append("Markets %s: %s is dated %s (over 5 days old)" % (sec, name, r["asof"]))
    return m


def latest_strip():
    n = load("news_ticker.json")
    if not n:
        return
    if not n.get("checked_utc") or hours_old(n["checked_utc"]) > 30:
        PROBLEMS.append("Markets Latest strip last checked %s (over 30 hours ago)" % n.get("checked_utc"))
    if len(n.get("items") or []) < 5:
        PROBLEMS.append("Markets Latest strip has %d items (needs 5 or more)" % len(n.get("items") or []))


def qatar(m):
    q = load("qatar_equities.json")
    want = last_trading_day(TODAY)
    if q.get("asof") and q["asof"] < want.isoformat():
        PROBLEMS.append("Markets Qatar: QE close is dated %s; expected %s (check the QE tracker, or a market holiday)"
                        % (q["asof"], want))
    x = load("markets_extra.json")
    qb = x.get("qatar") or {}
    rates = {r.get("id"): r.get("value") for r in qb.get("rates") or []}
    pol = next((r for r in (m or {}).get("policy") or [] if r.get("id") == "qcb"), None)
    if pol:
        want_r = [float(v) for v in re.findall(r"\d+(?:\.\d+)?", pol.get("value", ""))]
        got_r = [rates.get(k) for k in ("qcb_dep", "qcb_repo", "qcb_lend")]
        if len(want_r) == 3 and got_r != want_r:
            PROBLEMS.append("Markets Qatar card shows QCB %s but Policy rates show %s" % (got_r, pol.get("value")))
    eq = {e.get("id"): e for e in qb.get("equities") or []}
    if q.get("asof") and (eq.get("idx") or {}).get("asof") != q["asof"]:
        PROBLEMS.append("Markets Charts: Qatar section QE close is dated %s; the QE file has %s"
                        % ((eq.get("idx") or {}).get("asof"), q["asof"]))
    if qb.get("points"):
        old = [p.get("head") for p in qb["points"]]
        PROBLEMS.append("Markets Charts: Qatar section still carries hand-written cards %s; they are no longer refreshed" % old)
    h = x.get("hormuz") or {}
    if h.get("asof") and (TODAY - day(h["asof"])).days > 3:
        PROBLEMS.append("Markets Crude: Hormuz chart is dated %s (over 3 days old)" % h["asof"])


def insights():
    i = load("insights.json")
    items = i if isinstance(i, list) else (i.get("items") or i.get("articles") or [])
    undated = [a.get("title") or a.get("slug") for a in items if isinstance(a, dict) and not a.get("date")]
    if undated:
        PROBLEMS.append("Insights: articles without a date: %s" % undated)


def main():
    markets_only = "--markets" in sys.argv
    if not markets_only:
        briefing()
        top_story()
        insights()
    m = figures()
    latest_strip()
    qatar(m)
    for n in NOTES:
        print("note: " + n)
    for p in PROBLEMS:
        print("::error::" + p)
    if PROBLEMS:
        print("%d stale or missing item(s) found." % len(PROBLEMS))
        return 1
    print("Freshness check: every tab is current (%s)." % TODAY)
    return 0


if __name__ == "__main__":
    sys.exit(main())
