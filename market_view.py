"""Daily refresh of the Markets headline, "Where markets stand" summary and the "one action this week" panels
(data/market_view.json). The page reads this file; until it exists, the page keeps the text written into the HTML.

Why (owner, 9 Dec 2026): the 29 Nov Markets redesign typed this text into the page, so it stopped updating while
the figures below it kept refreshing. This script writes it every morning from the same official figures.

What it does
  1. Builds a numbered fact list from data/markets.json, data/market_history.json (via generate.market_facts) and
     the latest Brent prices on the Hormuz chart (data/markets_extra.json).
  2. Asks the editorial model for a headline, four summary rows (rates, currencies, crude, Qatar) and the action
     panels for three views (surplus cash, energy exporter, energy importer), using only those facts.
  3. Checks locally: every figure must appear in the fact list, word limits, banned phrases, plain opinion lines.
  4. An independent checker model (never the drafting model) confirms every figure, date and direction.
  5. Writes the file only when both checks pass. Otherwise the file is not touched and yesterday's text stays,
     with its own date line, so the page never shows unchecked text.

Highlights (owner, 13 Dec 2026): before the model is called, candidates() scores every fact by the size of its move
against a normal move (policy: |bp|/25 if announced in the last 7 days; money rates and yields: the larger of the
1 week and 4 week bp change / 10; FX: |4 week %| / 1.5; Brent: |change vs the previous reported point| / 5%).
Related rows are grouped so one event fills one slot (the Fed, the QCB, SOFR and the Fed funds effective rate move
together; so do the US Treasury yields; so do the currencies against the dollar). Scores below 1 are dropped and the
riyal peg is never a candidate (it cannot move). Groups are then ranked by score, with two rules (owner, 15 Dec 2026,
replacing the 7 day lead rule of 13 Dec): a central bank decision leads only while it is at most LEAD_DAYS days old
(largest move first, ties by most recent), and no group leads more than LEAD_MAX mornings running unless there is a
new decision or its score has grown by 1 or more. A decision that has led LEAD_MAX mornings in total
does not come back to the top, even after a morning away (owner, 16 Dec 2026). Past leads are kept in "lead_log" in the output file;
--reorder applies this to the highlights already in the file without a model call. The top 3 groups go to the model, which writes a headline and a
'why it matters' line for each; both pass the same figure check and checker model as every other line. No group
at 1 or above: highlights = [] and quiet = true.

The Qatar equities view and the riyal row are hand maintained and are not written here.
Never fails the daily briefing: the workflow runs it with continue-on-error.
Run by hand:  python market_view.py              (needs OPENROUTER_API_KEY)
              python market_view.py --dry-run    (prints the result; writes nothing)
              python market_view.py --selftest   (builds the prompt; no API call)
              python market_view.py --reorder    (re-ranks the highlights in the file; no API call)
Switch off:   repository variable BRIEF_MK2_VIEW=off
"""
import os, re, sys, json, datetime, argparse

import generate as g

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "market_view.json")
EXTRA = os.path.join(HERE, "data", "markets_extra.json")
ON = (os.environ.get("BRIEF_MK2_VIEW") or "on").strip().lower() not in ("off", "false", "0", "no")
DRAFT_MODEL = g.EDITORIAL_MODEL
CHECK_MODEL = g.CHECK_MODEL if g.CHECK_MODEL != g.EDITORIAL_MODEL else "anthropic/claude-sonnet-5.5"
ROWS = ("rates", "currencies", "crude", "qatar")
PROFILES = ("cash", "exp", "imp")
NOTES = ("currencies", "payments")  # Currencies sub tab note; 'Foreign payments' line in What it means for Qatar
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def now_doha():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=g.TZ_OFFSET)


def human(d):
    return "%s %d %s %d" % (d.strftime("%A"), d.day, MONTHS[d.month - 1], d.year)


def short(iso):
    try:
        d = datetime.date.fromisoformat(str(iso)[:10])
        return "%d %s" % (d.day, MONTHS[d.month - 1][:3])
    except Exception:
        return str(iso)


def clean(t):
    """House wording: no dashes or hyphens in visible copy, Treasury with a capital T, single spaces."""
    t = str(t or "").replace("—", ", ").replace("–", " to ").replace(" - ", ", ")
    t = re.sub(r"\b([Rr]e)-(?=[a-z])", r"\1", t)
    t = re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", " ", t)
    t = g._cap_treasury(t)
    return re.sub(r"\s+,", ",", re.sub(r"\s+", " ", t)).strip(" ,")


def facts():
    f = g.market_facts({"beats": {}})
    try:
        h = json.load(open(EXTRA, encoding="utf-8")).get("hormuz") or {}
    except Exception:
        h = {}
    pts = [p for p in h.get("points") or [] if p.get("v") is not None and not p.get("approx")]
    if pts:
        peak = max(pts, key=lambda p: p["v"])
        f["brent_peak"] = {"text": "Brent peak on the chart: $%s on %s" % (peak["v"], peak["d"]), "name": "", "url": ""}
        for i, p in enumerate(pts[-3:], 1):
            f["brent_%d" % i] = {"text": "Brent $%s on %s (%s)" % (p["v"], p["d"], p.get("label", "")),
                                 "name": (p.get("src") or {}).get("name"), "url": (p.get("src") or {}).get("url")}
    if h.get("points"):
        first = h["points"][0]
        f["brent_prewar"] = {"text": "Brent about $%s on %s, before the war" % (first["v"], first["d"]), "name": "", "url": ""}
        if pts and pts[-1] is not first:
            lv, fv = float(pts[-1]["v"]), float(first["v"])
            f["brent_vs_prewar"] = {"text": "Brent $%s on %s is $%.2f (%.0f%%) %s the pre war level of about $%s"
                                            % (pts[-1]["v"], pts[-1]["d"], abs(lv - fv), abs(lv / fv - 1) * 100,
                                               "above" if lv >= fv else "below", first["v"]), "name": "", "url": ""}
    f["qar_peg"] = {"text": "Qatari riyal fixed at 3.64 to the US dollar", "name": "", "url": ""}
    f.update(derived(pts))
    f.update(fx_directions())
    return f


# Payment cost direction (owner, 13 Dec 2026). The riyal is fixed to the dollar, so a currency that falls against the
# dollar makes payments in it CHEAPER in riyal (and dollars); one that rises makes them DEARER. Worked out here, in
# code, and given to the model as stated facts; direction_check() rejects any line that says the opposite.
FX_CCY = {"eurusd": ("EUR", False), "gbpusd": ("GBP", False), "audusd": ("AUD", False),
          "usdjpy": ("JPY", True), "usdinr": ("INR", True), "usdcny": ("CNY", True)}  # True: quoted as USD/CCY
CCY_WORDS = {"EUR": r"EUR|euros?", "GBP": r"GBP|sterling|pounds?", "AUD": r"AUD|Australian dollars?|Aussie dollars?",
             "JPY": r"JPY|yen", "INR": r"INR|rupees?", "CNY": r"CNY|yuan|renminbi|RMB"}


def fx_directions(today=None):
    """{fact id: fact} with 'ccy' and 'dir' ('cheaper' or 'dearer') for each currency against the dollar, from the
    same weekly closes as the 4 week change on the page. Unchanged (rounds to 0.0%) or stale rows are left out."""
    today = today or now_doha().date()
    try:
        mk = json.load(open(g.MARKETS_JSON, encoding="utf-8"))
        hist = json.load(open(g.MARKET_HISTORY, encoding="utf-8")).get("series", {})
    except Exception:
        return {}
    out = {}
    for r in mk.get("fx") or []:
        rid = r.get("id")
        if rid not in FX_CCY or r.get("stale"):
            continue
        pts = (hist.get(rid) or {}).get("points") or []
        if len(pts) < 5 or not pts[-5][1]:
            continue
        try:
            if (today - datetime.date.fromisoformat(str(pts[-1][0])[:10])).days > 21:
                continue
        except ValueError:
            continue
        ch = (pts[-1][1] / pts[-5][1] - 1) * 100
        if round(abs(ch), 1) == 0:
            continue
        ccy, inverse = FX_CCY[rid]
        weaker = ch > 0 if inverse else ch < 0
        d = "cheaper" if weaker else "dearer"
        move = ("the dollar %s %.1f%% against %s since %s (%s %+.1f%%), so %s is %s against the dollar"
                % ("up" if ch > 0 else "down", abs(ch), ccy, short(pts[-5][0]), r.get("name") or rid, ch, ccy,
                   "weaker" if weaker else "stronger")) if inverse else (
               "%s %s %.1f%% vs USD since %s" % (ccy, "down" if ch < 0 else "up", abs(ch), short(pts[-5][0])))
        out["fxdir_" + ccy.lower()] = {
            "text": "%s payments %s in riyal and dollars: %s (riyal fixed to the dollar)"
                    % (ccy, "cheaper" if weaker else "dearer (cost more)", move),
            "name": "", "url": "", "ccy": ccy, "dir": d}
    return out


_DEAR = re.compile(r"\b(?:costs? more|costlier|dearer|more expensive|pricier|higher (?:riyal |dollar )?costs?|"
                   r"(?:rais|increas|lift|push)\w*\b[^.;]{0,40}?\bcosts?\b|(?:rais|increas|lift)\w* (?:it|them)\b|costs? (?:rise|rises|rose|rising|go up|went up|climb\w*|increase\w*))\b", re.I)
_CHEAP = re.compile(r"\b(?:cheaper|cost less|costs less|less expensive|lower (?:riyal |dollar )?costs?|"
                    r"(?:lower|reduc|cut|eas)\w*\b[^.;]{0,40}?\bcosts?\b|(?:lower|reduc|cut)\w* (?:it|them)\b|costs? (?:fall|falls|fell|falling|drop\w*|ease\w*|go down|went down)|"
                    r"\b\w+ (?:payments|payables|bills|invoices) got cheaper)\b", re.I)
# 'Dollar payments cost more for euro budgets' looks at the dollar from a non dollar budget: the direction flips.
_FLIP = re.compile(r"\bdollar (?:payments|payables|bills|invoices|costs|imports|debt)\b[^.;]*\b(?:budgets?|based|earners?|"
                   r"revenues?|incomes?|companies|firms|subsidiaries)\b", re.I)
# 'Euro funding costs rise' is about interest, not the riyal cost of paying a euro bill: not a payment direction.
_RATE_COST = re.compile(r"\b(?:funding|borrowing|interest|financing|debt|loan|credit|hedg\w*|deposit|carry)\s+(?:costs?|rates?)\b", re.I)
_PAY_WORD = re.compile(r"\b(?:payments?|payables?|bills?|invoices?|imports?|suppliers?)\b", re.I)
_CLAUSE = re.compile(r"[.;:]\s+|\s*,\s*(?:and|but|while|whereas|though)\s+|\s+(?:but|while|whereas)\s+", re.I)


def direction_check(t, dirs):
    """Problems in one line: a currency paired with 'cost more / dearer / raises the cost' when the code says
    payments in it got cheaper in riyal, or with 'cheaper / lower cost' when the code says dearer."""
    out = []
    for cl in _CLAUSE.split(t or ""):
        dear, cheap = bool(_DEAR.search(cl)), bool(_CHEAP.search(cl))
        if dear == cheap:  # neither, or both in one clause: nothing to test
            continue
        if _RATE_COST.search(cl) and not _PAY_WORD.search(cl):  # interest cost, not payment cost
            continue
        said = "dearer" if dear else "cheaper"
        flip = bool(_FLIP.search(cl))
        for ccy, d in dirs.items():
            if not re.search(r"\b(?:%s)\b" % CCY_WORDS[ccy], cl, re.I):
                continue
            want = d if not flip else ("dearer" if d == "cheaper" else "cheaper")
            if said != want:
                out.append("says %s payments are %s, but the facts say %s payments are %s in riyal ('%s')"
                           % (ccy, said, ccy, d, cl.strip()[:120]))
    return out


def _rate(x):
    return float(str(x).strip().rstrip("%").strip())


def derived(pts):
    """Spreads and gaps the prompt asks for, calculated here so they are stated facts the local check accepts
    (the model is told not to calculate). Each is skipped when an input is missing or stale."""
    out = {}
    try:
        mk = json.load(open(g.MARKETS_JSON, encoding="utf-8"))
    except Exception:
        mk = {}
    pol = {r.get("id"): r for r in mk.get("policy") or [] if not r.get("stale")}
    mon = {r.get("id"): r for r in mk.get("money") or [] if not r.get("stale")}
    q, s = pol.get("qcb"), mon.get("sofr")
    if q and s:
        try:
            parts = [_rate(x) for x in str(q.get("value")).rstrip("%").split("/")]
            sofr = _rate(s.get("value"))
            if len(parts) == 3:
                for name, val in (("repo", parts[1]), ("deposit", parts[0])):
                    gap = round((val - sofr) * 100)
                    out["qcb_%s_sofr" % name] = {
                        "text": "QCB %s rate %.2f%% minus SOFR %.2f%% (SOFR as of %s): %s%d bp, so the QCB %s rate is %s SOFR"
                                % (name, val, sofr, s.get("asof"), "+" if gap >= 0 else "", gap, name,
                                   "above" if gap > 0 else "below" if gap < 0 else "level with"),
                        "name": "", "url": ""}
        except (ValueError, TypeError, AttributeError):
            pass
    if pts:
        last = pts[-1]
        peak = max(pts, key=lambda p: p["v"])
        lv = float(last["v"])
        if peak is not last:
            pv = float(peak["v"])
            out["brent_vs_peak"] = {"text": "Brent $%s on %s is $%.2f (%.0f%%) below the $%s peak of %s"
                                            % (last["v"], last["d"], pv - lv, (1 - lv / pv) * 100, peak["v"], peak["d"]),
                                    "name": "", "url": ""}
    return out

HL_MAX = 3
HL_MIN = 1.0
LEAD_DAYS = 2  # a central bank decision leads for the two mornings after it, then ranks by score (owner, 15 Dec 2026)
SAME_DECISION_DAYS = 5
LEAD_MAX = 2   # no group leads more than this many mornings running without a new development
# One event fills one slot: rows that move together share a group. The riyal peg is never scored (it cannot move).
HL_GROUP = {"p_fed": "usd", "p_qcb": "usd", "sofr": "usd", "effr": "usd",
            "ust3m": "ust", "ust2y": "ust", "ust10y": "ust",
            "p_ecb": "eur", "estr": "eur", "p_boe": "gbp", "p_rbi": "inr", "p_pboc": "cny",
            "eurusd": "fx", "gbpusd": "fx", "usdjpy": "fx", "usdinr": "fx", "usdcny": "fx", "audusd": "fx",
            "brent": "crude"}
HL_TAG = {"ust": "Money markets", "fx": "FX", "crude": "Crude"}


def lead_log():
    """Past top stories, oldest first: [{date, group, score, policy_date}]."""
    try:
        v = json.load(open(OUT, encoding="utf-8")).get("lead_log")
    except Exception:
        v = None
    return [e for e in v if isinstance(e, dict) and e.get("date") and e.get("group")] if isinstance(v, list) else []


def newer(d, last):
    """True when decision date d is a new decision, not the same one redated (announced 9 Dec, effective 10 Dec)."""
    if not d or not last:
        return bool(d)
    return (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(last)).days > SAME_DECISION_DAYS


def rested(c, log, today):
    """True when this group has led the last LEAD_MAX mornings and nothing new has happened since it first led."""
    past = sorted((e for e in log if e["date"] < today.isoformat()), key=lambda e: e["date"], reverse=True)
    run, nxt = [], today
    for e in past:
        d = datetime.date.fromisoformat(e["date"])
        if e["group"] != c["id"] or (nxt - d).days > 3:
            break
        run.append(e)
        nxt = d
    if len(run) < LEAD_MAX:
        return False
    if newer(c.get("event_date"), max(e.get("policy_date") or "" for e in run)):
        return False
    return c["score"] - float(run[-1].get("score") or 0) < 1.0


def spent(c, log, today):
    """True when a central bank decision has already led LEAD_MAX mornings in total, running or not, and neither a newer
    decision nor a score grown by 1 or more has come since. The money rates it moved stay high for four weeks, so
    without this the same decision returns to the top after one morning away (seen 16 Dec 2026)."""
    past = [e for e in log if e["date"] < today.isoformat() and e["group"] == c["id"]]
    last = max((e.get("policy_date") or "" for e in past), default="")
    if not last or newer(c.get("event_date"), last):
        return False
    led = sorted((e for e in past if (e.get("policy_date") or "") == last), key=lambda e: e["date"])
    return len(led) >= LEAD_MAX and c["score"] - float(led[0].get("score") or 0) < 1.0


REPEAT_DAYS = 7  # a story that has led once does not lead again within a week unless it grows (owner, 21 Dec 2026)
MISSED_DAYS = 7  # a central bank decision that never led gets its turn within a week of the announcement (owner, 21 Dec 2026)


def repeat(c, log, today):
    """True when this same story (same group, same data date) already led on an earlier morning in the last
    REPEAT_DAYS days and its score has not grown by 1 or more. Stops Friday's move leading again on Monday after a
    morning away (seen 21 Dec 2026: AUD on 18 Dec data led 19 Dec and again 21 Dec). Older log entries carry no
    data date, so for them the same group and the same score (to 0.01) counts as the same story."""
    for e in log:
        if e["date"] >= today.isoformat() or e["group"] != c["id"]:
            continue
        if (today - datetime.date.fromisoformat(e["date"])).days > REPEAT_DAYS:
            continue
        same = (e.get("data_date") == c.get("date")) if e.get("data_date") else abs(float(e.get("score") or 0) - c["score"]) < 0.01
        if same and c["score"] - float(e.get("score") or 0) < 1.0:
            return True
    return False


def missed(c, log, today):
    """True when a central bank decision announced in the last MISSED_DAYS days has never led (for example because its
    announcement date was missing when it was announced: ECB, 17 Dec 2026). It then ranks as a fresh decision."""
    ev = c.get("event_date")
    if not ev or (today - datetime.date.fromisoformat(ev)).days > MISSED_DAYS:
        return False
    return not any(e["group"] == c["id"] and e.get("policy_date") and not newer(ev, e["policy_date"])
                   for e in log if e["date"] < today.isoformat())


def candidates(today=None, log=None):
    """Score each fact by its move against a normal move, in code, before any model call. Returns
    (ranked groups kept for the model, every scored row, extra facts the groups cite)."""
    today = today or now_doha().date()
    try:
        mk = json.load(open(g.MARKETS_JSON, encoding="utf-8"))
    except Exception:
        mk = {}
    try:
        hist = json.load(open(g.MARKET_HISTORY, encoding="utf-8")).get("series", {})
    except Exception:
        hist = {}
    rows, extra = [], {}

    def recent(d, days=21):
        try:
            return 0 <= (today - datetime.date.fromisoformat(str(d)[:10])).days <= days
        except ValueError:
            return False

    for r in mk.get("policy") or []:
        if r.get("stale") or not r.get("id") or r.get("change_bp") is None or not r.get("since"):
            continue
        try:
            age = (today - datetime.date.fromisoformat(str(r["since"])[:10])).days
        except ValueError:
            continue
        sc = abs(r["change_bp"]) / 25.0 if 0 <= age <= 7 else 0.0
        rows.append({"id": "p_" + r["id"], "score": round(sc, 2), "date": r["since"], "kind": "policy",
                     "basis": "%+d bp announced %s (%d days ago)" % (r["change_bp"], r["since"], age)})
    for grp in ("money", "fx"):
        for r in mk.get(grp) or []:
            pts = (hist.get(r.get("id")) or {}).get("points") or []
            if r.get("stale") or not r.get("id") or len(pts) < 5 or not recent(pts[-1][0]):
                continue
            now_d, now_v = pts[-1]
            if grp == "money":
                w1, w4 = (now_v - pts[-2][1]) * 100, (now_v - pts[-5][1]) * 100
                sc = max(abs(w1), abs(w4)) / 10.0
                extra[r["id"] + "_1w"] = {"text": "%s change since %s: %+d bp (weekly closes, latest %s)"
                                                  % (r.get("name"), pts[-2][0], round(w1), now_d), "name": r.get("source_name"), "url": r.get("source_url")}
                basis = "1 week %+d bp, 4 weeks %+d bp (typical move 10 bp)" % (round(w1), round(w4))
            else:
                if not pts[-5][1]:
                    continue
                w4 = (now_v / pts[-5][1] - 1) * 100
                sc = abs(w4) / 1.5
                basis = "4 weeks %+.1f%% (typical move 1.5%%)" % w4
            rows.append({"id": r["id"], "score": round(sc, 2), "date": now_d, "kind": grp, "basis": basis})
    try:
        h = json.load(open(EXTRA, encoding="utf-8")).get("hormuz") or {}
    except Exception:
        h = {}
    bp = [p for p in h.get("points") or [] if p.get("v") is not None and not p.get("approx")]
    if len(bp) >= 2 and recent(bp[-1]["d"], 14) and float(bp[-2]["v"]):
        a, b = float(bp[-2]["v"]), float(bp[-1]["v"])
        pc = (b / a - 1) * 100
        extra["brent_move"] = {"text": "Brent moved from $%s on %s to $%s on %s: %+.1f%%" % (bp[-2]["v"], bp[-2]["d"], bp[-1]["v"], bp[-1]["d"], pc),
                               "name": (bp[-1].get("src") or {}).get("name"), "url": (bp[-1].get("src") or {}).get("url")}
        rows.append({"id": "brent", "score": round(abs(pc) / 5.0, 2), "date": bp[-1]["d"], "kind": "crude",
                     "basis": "%+.1f%% vs the previous reported point (typical move 5%%)" % pc})
    rows.sort(key=lambda x: -x["score"])
    groups = {}
    for x in rows:
        # a central bank move announced in the last 7 days is always kept, whatever its score (owner, 13 Dec 2026)
        if (x["score"] >= HL_MIN or (x["kind"] == "policy" and x["score"] > 0)) and x["id"] in HL_GROUP:
            groups.setdefault(HL_GROUP[x["id"]], []).append(x)
    out = []
    for gid, mem in groups.items():
        pol = [m for m in mem if m["kind"] == "policy"]
        lead = pol[0] if pol else mem[0]  # a central bank decision leads its group; the money rates follow it
        tag = HL_TAG.get(gid) or ("Rates" if pol else "Money markets")
        refs = []
        for m in mem:
            refs.append("brent_move" if m["id"] == "brent" else m["id"])
            if m["id"] + "_1w" in extra:
                refs.append(m["id"] + "_1w")
        recent_pol = [m for m in pol if m["score"] > 0]  # policy score > 0 only when announced in the last 7 days
        fresh = [m for m in recent_pol if (today - datetime.date.fromisoformat(str(m["date"])[:10])).days <= LEAD_DAYS]
        out.append({"id": gid, "tag": tag, "date": str(lead["date"])[:10], "score": max(m["score"] for m in mem),
                    "lead": lead["id"], "members": [m["id"] for m in mem], "facts": refs,
                    "event_date": max((str(m["date"])[:10] for m in recent_pol), default=""),
                    "policy_bp": max((m["score"] * 25 for m in fresh), default=0),
                    "policy_date": max((str(m["date"])[:10] for m in fresh), default="")})
    log = lead_log() if log is None else log
    for c in out:
        c["rested"] = rested(c, log, today)
        c["spent"] = spent(c, log, today)
        c["repeat"] = repeat(c, log, today)
        if not c["policy_bp"] and missed(c, log, today):
            c["missed"] = True
            c["policy_date"] = c["event_date"]
            c["policy_bp"] = max((m["score"] * 25 for m in groups[c["id"]] if m["kind"] == "policy" and m["score"] > 0), default=25)
            c["repeat"] = False
    out.sort(key=rank_key)
    if out and (out[0]["spent"] or out[0]["repeat"]):
        out = []  # nothing new: the page shows its quiet day line, not a story readers have already seen
    return out[:HL_MAX], rows, extra


def rank_key(c):
    """Ranking rule (owner, 15 Dec 2026): a decision at most LEAD_DAYS days old first (largest move, then most
    recent); then by score; then a group that has already led LEAD_MAX mornings running; last, a decision that has
    had its LEAD_MAX mornings (owner, 16 Dec 2026: it does not come back to the top)."""
    if c.get("spent"):
        return (3, 0, 0, -c["score"])
    if c.get("rested") or c.get("repeat"):
        return (2, 0, 0, -c["score"])
    if c.get("policy_bp"):
        return (0, -c["policy_bp"], -datetime.date.fromisoformat(c["policy_date"]).toordinal(), -c["score"])
    return (1, 0, 0, -c["score"])


def reorder_file(today=None):
    """Apply the ranking rule to the highlights already in data/market_view.json, in code only (no model call).
    Returns the reordered file, or None when it has no highlights."""
    v = json.load(open(OUT, encoding="utf-8"))
    hls = v.get("highlights") or []
    if not hls:
        return None
    cands = {c["id"]: c for c in candidates(today)[0]}
    def key(h):
        c = cands.get(h.get("group")) or {"score": h.get("score") or 0}
        return rank_key(c)
    v["highlights"] = sorted(hls, key=key)
    top = v["highlights"][0].get("group")  # the log must record the story that really leads
    for e in v.get("lead_log") or []:
        if e.get("date") == v.get("date") and top in cands and e.get("group") != top:
            e.update({"group": top, "score": cands[top]["score"], "policy_date": cands[top]["event_date"]})
    return v


def hl_prompt(cands):
    if not cands:
        return ""
    lines = "\n".join("   H%d: group %s, tag %s, date %s, score %.2f. Lead fact [%s]; also moved: %s. Use facts %s."
                      % (i, c["id"], c["tag"], short(c["date"]), c["score"], c["lead"],
                         ", ".join("[%s]" % m for m in c["members"] if m != c["lead"]) or "none",
                         ", ".join("[%s]" % f for f in c["facts"])) for i, c in enumerate(cands, 1))
    return ("5. highlights: exactly %d items, one per candidate below, in the same order (they are ranked in code: a central bank "
            "decision from the last 2 days first, then by "
            "the size of the move against a normal move; a story that has already led for 2 mornings goes last). For each write:\n"
            "   headline = 6 to 14 words, what moved, with its key figure and its date (for example 'Fed raises 25 bp "
            "to 4.00 to 4.25%% on 9 Dec; QCB follows the same day'). No full stop.\n"
            "   why = one sentence, 8 to 22 words, that STARTS with the consequence for a corporate Treasury (funding "
            "cost, deposit income, payment cost, hedging, budget), then the practical check (for example 'Riyal and "
            "dollar borrowing costs rise; check floating rate debt and deposit renewals.'). End with a full stop.\n"
            "   tag and date: copy them from the candidate.\n"
            "   Qatar lines stay neutral and factual. Treasury always with a capital T.\n"
            "CANDIDATES:\n%s\n" % (len(cands), lines))


def shape_hl(data, cands):
    got = data.get("highlights") if isinstance(data.get("highlights"), list) else []
    out = []
    for i, c in enumerate(cands):
        h = got[i] if i < len(got) and isinstance(got[i], dict) else {}
        # tag, date and score come from the code, never from the model
        out.append({"tag": c["tag"], "date": c["date"], "score": c["score"], "group": c["id"],
                    "headline": clean(h.get("headline")).rstrip("."), "why": clean(h.get("why"))})
    return out


def prompt(fx, date_human, fixes=None, cands=None, prev=None):
    lst = "\n".join("[%s] %s" % (k, v["text"]) for k, v in fx.items())
    p = ("You write the top of the Markets page for The AI Treasurer, read by CFOs and group treasurers, many in the "
         "Gulf. Today is %s. Use ONLY the facts below. Every figure you write must appear in a fact exactly as written "
         "there (you may round a rate to two decimals or a price to the dollar); do not calculate new numbers, and use "
         "the gaps and spreads given in the facts instead. For pairs quoted as EUR/USD, GBP/USD or AUD/USD a negative "
         "change means that currency fell against the dollar; write it as 'EUR down 2.1%%' using the fact's figure, "
         "never an inverted number. Write "
         "dates as '4 Dec', never as 2026-12-04.\n\n"
         "Write:\n"
         "1. headline: 5 to 12 words, the state of rates, the dollar and crude in one line (for example 'Rates rising, "
         "the dollar firmer, crude near $95.'). End with a full stop.\n"
         "2. rows: four factual summaries, 12 to 34 words (never more than 40) each, no advice:\n"
         "   rates = the latest central bank decisions (Fed, ECB, BoE, RBI, QCB) with size and date of the last move;\n"
         "   currencies = how the dollar moved against the listed currencies since the date shown in the facts;\n"
         "   crude = latest Brent price and date, against the peak and the pre war level;\n"
         "   qatar = the QCB repo rate against SOFR, with the gap in basis points exactly as stated in the facts, only if "
         "that gap is given.\n"
         "3. profiles: for each reader view give a = the one action this week (8 to 22 words, a plain instruction: "
         "check, list, compare, move, confirm) and pts = exactly 3 short supporting points (6 to 24 words each, at "
         "least one with a figure from the facts). Views:\n"
         "   cash = a company holding surplus cash;\n"
         "   exp = an energy exporter earning dollars from crude (the facts give Brent only: never mention gas, gas "
         "prices or gas revenue);\n"
         "   imp = an energy importer paying for fuel and imports in foreign currency.\n"
         "4. notes: currencies = 12 to 34 words (never more than 40) for the Currencies panel: what the moves against the dollar mean for "
         "the riyal cost of payments in each currency, with figures; payments = 12 to 34 words (never more than 40) for 'Foreign payments' "
         "in 'What it means for Qatar', the same point in plain words.\n@@HL@@\n"
         "PAYMENT DIRECTION: readers budget in riyal, which is fixed to the dollar. A currency DOWN against the dollar "
         "makes payments in it CHEAPER in riyal; a currency UP against the dollar makes them DEARER. Copy the direction "
         "from the [fxdir_...] facts, never work it out yourself, and write it from the riyal view (for example 'EUR "
         "payments got cheaper in riyal'), not from a euro or sterling budget.\n"
         "CONSEQUENCES: state only what follows directly from a fact (a rate move changes funding cost and deposit "
         "income; a currency move changes the riyal cost of payments in it; a Brent move changes crude export "
         "revenue). Never add a link the facts do not give: no gas, no fuel bills or pass through, no budget "
         "assumptions, no claims about what a budget or forecast uses.\n"
         "LENGTH: the check rejects any line over its word limit, so aim for the middle of each range.\n"
         "RULES: commentary, not a forecast. Never recommend a named product, a trade, or buying or selling a security. "
         "Not investment advice. Neutral about every central bank; nothing negative toward Qatar, QatarEnergy or Woqod "
         "(the QCB and the riyal peg may be mentioned factually). Brand voice, no personal name. No dashes or hyphens "
         "in the text (write 'pre war', 'year to date'). " % date_human) + g.CLARITY + "\n" + g.STYLE + (
         "\n\nReturn STRICT JSON only: {\"headline\": \"...\", \"rows\": {\"rates\": \"...\", \"currencies\": \"...\", "
         "\"crude\": \"...\", \"qatar\": \"...\"}, \"profiles\": {\"cash\": {\"a\": \"...\", \"pts\": [\"...\", \"...\", "
         "\"...\"]}, \"exp\": {...}, \"imp\": {...}}, \"notes\": {\"currencies\": \"...\", \"payments\": \"...\"}%s}\n\nFACTS:\n" % (
         ", \"highlights\": [{\"tag\": \"...\", \"date\": \"...\", \"headline\": \"...\", \"why\": \"...\"}]" if cands else "") + lst)
    p = p.replace("@@HL@@", hl_prompt(cands))
    if fixes:
        p += "\n\nYOUR PREVIOUS DRAFT FAILED THE CHECK: %s. Fix every problem." % fixes
    if prev:
        p += ("\n\nYOUR PREVIOUS DRAFT (JSON):\n%s\nRewrite ONLY the lines named as failing above. Copy every other "
              "line exactly as it is; they passed and are kept as they are." % json.dumps(prev, ensure_ascii=False))
    return p


def shape(data, cands=None):
    rows = data.get("rows") or {}
    prof = data.get("profiles") or {}
    return {"headline": clean(data.get("headline")),
            "rows": {k: clean(rows.get(k)) for k in ROWS},
            "profiles": {k: {"a": clean((prof.get(k) or {}).get("a")),
                             "pts": [clean(x) for x in ((prof.get(k) or {}).get("pts") or [])]} for k in PROFILES},
            "highlights": shape_hl(data, cands or []),
            "notes": {k: clean((data.get("notes") or {}).get(k)) for k in NOTES}}


def texts(v):
    out = [("headline", v["headline"])] + [("row " + k, v["rows"][k]) for k in ROWS]
    for k in PROFILES:
        out.append(("%s action" % k, v["profiles"][k]["a"]))
        out += [("%s point %d" % (k, i), t) for i, t in enumerate(v["profiles"][k]["pts"], 1)]
    for i, h in enumerate(v.get("highlights") or [], 1):
        out += [("highlight %d headline" % i, h["headline"]), ("highlight %d why" % i, h["why"])]
    if "notes" in v:
        out += [("note " + k, (v.get("notes") or {}).get(k, "")) for k in NOTES]
    return out


def local_check(v, fx):
    allowed = g._nums(" ".join(x["text"] for x in fx.values()).replace("+", " ").replace("-", " "))
    allowed |= {"2026", "2027", "1", "2", "3", "4", "5"}
    for x in list(allowed):  # rounding is allowed: $91.44 may read "$91", 2.445% may read "2.45%"
        try:
            allowed |= {str(int(float(x))), str(round(float(x))), "%.2f" % float(x), "%.1f" % float(x)}
        except ValueError:
            pass
    lim = {"headline": (5, 12), "row": (12, 40), "action": (8, 22), "point": (6, 24), "hl": (6, 16), "why": (8, 24),
           "note": (12, 40)}
    dirs = {x["ccy"]: x["dir"] for x in fx.values() if x.get("ccy") and x.get("dir")}
    out = []
    for k in PROFILES:
        if len(v["profiles"][k]["pts"]) != 3:
            out.append("%s needs exactly 3 points" % k)
    for label, t in texts(v):
        if not t:
            out.append("%s is empty" % label)
            continue
        if label.startswith("highlight"):
            kind = "hl" if label.endswith("headline") else "why"
        elif label.startswith("note"):
            kind = "note"
        else:
            kind = "headline" if label == "headline" else label.split()[0] if label.startswith("row") else label.split()[1]
        lo, hi = lim[kind]
        w = len(t.split())
        if not lo <= w <= hi:
            out.append("%s is %d words (%d to %d)" % (label, w, lo, hi))
        extra = sorted(x for x in g._nums(t) - allowed if x.rstrip("0").rstrip(".") not in allowed)
        if extra:
            out.append("%s uses figures not in the facts: %s" % (label, ", ".join(extra)))
        if re.search(r"\d{4}-\d{2}-\d{2}", t):
            out.append("%s writes a date as yyyy-mm-dd" % label)
        for x in direction_check(t, dirs):
            out.append("%s direction: %s" % (label, x))
        hits = g._lint([t])
        if hits:
            out.append("%s banned phrases: %s" % (label, ", ".join(hits)))
        if kind == "hl":
            if not g._nums(t):
                out.append("%s has no key figure" % label)
            if not re.search(r"\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", t):
                out.append("%s has no date written as '9 Dec'" % label)
        if kind == "why" and not re.match(r"^[A-Z]", t):
            out.append("%s must be a sentence starting with a capital letter" % label)
        if "action" in label or "point" in label:
            vague = g._lint_view([t])
            if vague:
                out.append("%s is not plain: %s" % (label, ", ".join(vague)))
    return out


def model_check(v, fx):
    lst = "\n".join("[%s] %s" % (k, x["text"]) for k, x in fx.items())
    body = "\n".join("%d. %s: %s" % (i, label, t) for i, (label, t) in enumerate(texts(v), 1))
    p = ("You are the independent checker for The AI Treasurer. You did not write these lines. Fail a line if ANY test "
         "fails: (1) every figure, date, name and direction (up or down, raised or cut, above or below) matches the FACTS "
         "exactly; nothing invented, overstated or miscalculated; (2) it is not a forecast stated as fact; (3) no "
         "investment advice, no named product, no instruction to trade, buy or sell; (4) nothing negative toward Qatar, "
         "QatarEnergy or Woqod; (5) action lines are plain and precise, in everyday words; (6) a highlight headline states "
         "what moved with the right figure and date, and its 'why' line states a Treasury consequence that follows "
         "from the facts, without inventing figures; (7) any payment cost direction (cheaper or dearer in riyal) matches the "
         "[fxdir_...] facts: a currency down against the dollar makes payments in it cheaper in riyal.\n"
         "Return STRICT JSON only: {\"checks\": [{\"n\": 1, \"pass\": true, \"reasons\": \"\"}]}, one entry per line, "
         "with a short specific reason for every fail.\n\nFACTS:\n%s\n\nLINES:\n%s" % (lst, body))
    data = g._json(g._ask(p, CHECK_MODEL, max_tokens=4000, search=False, label="markets check"), "markets top check")
    got = {}
    for c in data.get("checks") or []:
        try:
            got[int(c.get("n"))] = c
        except (TypeError, ValueError):
            pass
    fails = []
    for i, (label, _) in enumerate(texts(v), 1):
        c = got.get(i)
        if not c or c.get("pass") is not True:
            fails.append("%s: %s" % (label, (c or {}).get("reasons") or "no verdict"))
    return fails


def _get(v, label):
    return dict(texts(v)).get(label)


def _set(v, label, t):
    """Write one line back by its texts() label."""
    w = label.split()
    if label == "headline":
        v["headline"] = t
    elif w[0] == "row":
        v["rows"][w[1]] = t
    elif w[0] == "note":
        v.setdefault("notes", {})[w[1]] = t
    elif w[0] == "highlight":
        i = int(w[1]) - 1
        if i < len(v.get("highlights") or []):
            v["highlights"][i][w[2]] = t
    elif w[0] in PROFILES and w[1] == "action":
        v["profiles"][w[0]]["a"] = t
    elif w[0] in PROFILES and w[1] == "point":
        pts = v["profiles"][w[0]]["pts"]
        i = int(w[2]) - 1
        if i < len(pts):
            pts[i] = t


def failed_labels(v, problems):
    """Labels of the lines named in the problems; a profile with the wrong number of points fails as a whole."""
    labels = [label for label, _ in texts(v)]
    bad = set()
    for p in problems:
        p = re.sub(r"^(?:local figure and wording check|independent checker model): ", "", p)
        for k in PROFILES:
            if p.startswith(k + " needs"):
                bad |= {x for x in labels if x.split()[0] == k}
        for x in sorted(labels, key=len, reverse=True):
            if p.startswith(x + " ") or p.startswith(x + ":"):
                bad.add(x)
                break
        else:
            if not any(p.startswith(k + " needs") for k in PROFILES):
                return None  # a problem not tied to one line: redraft everything
    return bad


def merge(prev, new, bad):
    """Keep every line of prev that passed; take only the failing lines from new."""
    if not prev or bad is None:
        return new
    for k in PROFILES:
        if len(prev["profiles"][k]["pts"]) != 3 or len(new["profiles"][k]["pts"]) != 3:
            bad = bad | {x for x, _ in texts(prev) if x.split()[0] == k}
    out = json.loads(json.dumps(prev))
    for k in PROFILES:
        if any(x.split()[0] == k for x in bad):
            if len(new["profiles"][k]["pts"]) != len(prev["profiles"][k]["pts"]):
                out["profiles"][k]["pts"] = list(new["profiles"][k]["pts"])
    for label, _ in texts(out):
        if label in bad:
            t = _get(new, label)
            if t is not None:
                _set(out, label, t)
    return out


DRAFTS = 3  # owner, 23 Dec 2026: the 4 AM run must publish; redrafts change only the failing lines


def build(date_human, cands=None, extra=None):
    fx = facts()
    fx.update(extra or {})
    if len(fx) < 10:
        raise ValueError("too few market facts (%d)" % len(fx))
    fixes = None
    problems = []
    prev = None   # last well formed draft
    bad = None    # its failing lines
    for attempt in range(1, DRAFTS + 1):
        raw = g._ask(prompt(fx, date_human, fixes, cands, prev if bad is not None else None), DRAFT_MODEL,
                     max_tokens=8000, search=False, label="markets text")
        try:
            data = g._json(raw, "markets top")
        except ValueError:
            data = None
        if not isinstance(data, dict):
            problems = ["the draft reply was not valid JSON (%d characters; cut off or malformed)" % len(raw or "")]
        else:
            v = merge(prev, shape(data, cands), bad)
            problems = local_check(v, fx)
            stage = "local figure and wording check"
            if not problems:
                problems = model_check(v, fx)
                stage = "independent checker model"
            if not problems:
                return v, []
            problems = ["%s: %s" % (stage, x) for x in problems]
            prev, bad = v, failed_labels(v, problems)
        print("markets top: draft %d of %d failed (%d problem%s):" % (attempt, DRAFTS, len(problems), "" if len(problems) == 1 else "s"))
        for x in problems:
            print("  - " + x[:400])
        fixes = "; ".join(problems)[:3000]
    return None, problems


def declined(reason):
    """Log a refusal to publish so it is visible in the Actions run (annotation) and in the step log."""
    print("markets top: NOT PUBLISHED. %s. data/market_view.json left as it is (still dated %s)." % (reason, _current_date()))
    print("::warning title=Markets headline not refreshed::%s" % reason.replace("\n", " ")[:900])
    return 0


def _current_date():
    try:
        return json.load(open(OUT, encoding="utf-8")).get("date") or "unknown"
    except Exception:
        return "missing"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--reorder", action="store_true")
    a = ap.parse_args()
    d = now_doha()
    if a.selftest:
        fx = facts()
        cands, rows, extra = candidates(d.date())
        fx.update(extra)
        p = prompt(fx, human(d), None, cands)
        assert len(fx) >= 10 and "FACTS:" in p, "prompt did not build"
        assert all(c["score"] >= HL_MIN or c["event_date"] for c in cands) and len(cands) <= HL_MAX, "highlight ranking broken"
        assert [rank_key(c) for c in cands] == sorted(rank_key(c) for c in cands), "highlights not in rank order"
        t = [{"id": "ust", "score": 2.7, "policy_bp": 0, "policy_date": ""},
             {"id": "usd", "score": 0.4, "policy_bp": 10, "policy_date": "2026-12-09"},
             {"id": "x50", "score": 2.0, "policy_bp": 50, "policy_date": "2026-12-05"},
             {"id": "x10", "score": 0.4, "policy_bp": 10, "policy_date": "2026-12-11"},
             {"id": "fx", "score": 2.48, "policy_bp": 0, "policy_date": ""}]
        assert [c["id"] for c in sorted(t, key=rank_key)] == ["x50", "x10", "usd", "ust", "fx"], \
            "a fresh central bank decision must rank first (largest move, then most recent)"
        # lead rotation (owner, 15 Dec 2026)
        day = datetime.date
        lg = [{"date": "2026-12-13", "group": "usd", "score": 2.6, "policy_date": "2026-12-09"},
              {"date": "2026-12-14", "group": "usd", "score": 2.6, "policy_date": "2026-12-09"}]
        c0 = {"id": "usd", "score": 2.6, "event_date": "2026-12-09"}
        assert rested(c0, lg, day(2026, 12, 15)), "a story that led two mornings must step down"
        assert not rested(c0, lg[1:], day(2026, 12, 15)), "one morning is not enough to step down"
        assert not rested(dict(c0, event_date="2026-12-15"), lg, day(2026, 12, 15)), "a new decision may lead again"
        assert not rested(dict(c0, score=3.6), lg, day(2026, 12, 15)), "a much larger move may lead again"
        assert not rested(dict(c0, id="ust"), lg, day(2026, 12, 15)), "another group is not affected"
        assert rank_key(dict(c0, policy_bp=25, policy_date="2026-12-09", rested=True)) > rank_key({"score": 1.0}), "a rested story goes last"
        lg2 = lg + [{"date": "2026-12-15", "group": "fx", "score": 1.81, "policy_date": ""}]
        assert spent(c0, lg2, day(2026, 12, 16)), "a decision must not return after a morning away"
        assert spent(dict(c0, event_date=""), lg2, day(2026, 12, 20)), "nor through the money rates it moved"
        assert not spent(c0, lg2[1:], day(2026, 12, 16)), "one morning does not use a decision up"
        assert not spent(dict(c0, event_date="2026-12-16"), lg2, day(2026, 12, 16)), "a new decision may lead"
        assert spent(dict(c0, event_date="2026-12-10"), lg2, day(2026, 12, 16)), "the same decision redated is not new"
        assert not spent(dict(c0, score=3.6), lg2, day(2026, 12, 16)), "a much larger move may lead again"
        assert rank_key(dict(c0, spent=True)) > rank_key(dict(c0, rested=True)), "a used decision goes last"
        # repeats and missed decisions (owner, 21 Dec 2026)
        lg3 = [{"date": "2026-12-19", "group": "fx", "score": 1.97, "policy_date": "", "data_date": "2026-12-18"},
               {"date": "2026-12-20", "group": "ust", "score": 1.8, "policy_date": "", "data_date": "2026-12-18"}]
        cf = {"id": "fx", "score": 1.97, "date": "2026-12-18", "event_date": ""}
        assert repeat(cf, lg3, day(2026, 12, 21)), "a story that led once must not lead again after a morning away"
        assert repeat(cf, [dict(lg3[0], data_date=None)], day(2026, 12, 21)), "old log entries match by score"
        assert not repeat(dict(cf, date="2026-12-21", score=1.5), lg3, day(2026, 12, 22)), "new data is a new story"
        assert not repeat(dict(cf, score=3.0), lg3, day(2026, 12, 21)), "a much larger move may lead again"
        assert not repeat(cf, lg3, day(2026, 12, 30)), "after a week the rule lapses"
        ce = {"id": "eur", "score": 1.0, "date": "2026-12-17", "event_date": "2026-12-17"}
        assert missed(ce, lg3, day(2026, 12, 21)), "a decision that never led must get its turn"
        assert not missed(ce, lg3 + [{"date": "2026-12-18", "group": "eur", "score": 1.0, "policy_date": "2026-12-17"}], day(2026, 12, 21)), \
            "a decision that led is not missed"
        assert not missed(ce, lg3, day(2026, 12, 28)), "a missed decision lapses after a week"
        assert not missed(c0, lg2, day(2026, 12, 16)), "the Fed decision of 9 Dec led and is not missed"
        assert rank_key(dict(cf, repeat=True)) > rank_key({"score": 1.0}), "a repeat goes behind any new story"
        assert "qar_peg" not in [r["id"] for r in rows], "the riyal peg must never be a highlight"
        # payment cost direction (owner, 13 Dec 2026): weaker vs the dollar = cheaper in riyal; stronger = dearer
        dd = {"EUR": "cheaper", "GBP": "cheaper", "JPY": "cheaper", "AUD": "cheaper", "INR": "dearer"}
        bad = ["The dollar gained on most currencies, which raises the riyal cost of euro, sterling and yen payments.",
               "Rupee payables got cheaper.",
               "A firmer dollar raises the riyal cost of euro and sterling bills, and lowers it for rupee bills.",
               "EUR payments cost more in riyal after EUR fell 2.1%.",
               "Rupee invoices are now cheaper in riyal."]
        good = ["EUR payments got cheaper in riyal, with EUR down 2.1% since 13 Nov.",
                "A firmer dollar lowers the riyal cost of euro and sterling bills, and raises it for rupee bills.",
                "Rupee payables cost more in riyal; the dollar fell 1.9% against INR.",
                "Dollar payments cost more for euro, sterling and Australian dollar budgets; check open invoices by currency.",
                "With EUR down 2.1% since 13 Nov, dollar revenue buys more euro costs.",
                "Riyal and dollar floating rate interest costs rise; check debt reset dates and deposit renewals this month."]
        for t in bad:
            assert direction_check(t, dd), "direction check missed an inverted line: " + t
        for t in good:
            assert not direction_check(t, dd), "direction check rejected a correct line: %s (%s)" % (t, direction_check(t, dd))
        assert not direction_check("Euro funding costs rise and euro deposit income improves.", {"EUR": "cheaper"}), \
            "an interest cost is not a payment cost (23 Dec 2026)"
        assert direction_check("Euro funding costs rise, so euro payments cost more.", {"EUR": "cheaper"}), \
            "a payment line beside an interest cost must still be checked"
        # redraft keeps the lines that passed (owner, 23 Dec 2026)
        va = {"headline": "A", "rows": {k: "r" + k for k in ROWS}, "notes": {k: "n" + k for k in NOTES},
              "profiles": {k: {"a": "a" + k, "pts": ["p1", "p2", "p3"]} for k in PROFILES},
              "highlights": [{"headline": "h1", "why": "w1"}, {"headline": "h2", "why": "w2"}]}
        vb = json.loads(json.dumps(va))
        vb["profiles"]["exp"]["a"], vb["profiles"]["cash"]["a"] = "Bexp", "Bcash"
        vb["highlights"][0]["why"], vb["highlights"][1]["why"] = "W1", "W2"
        vb["rows"]["rates"] = "Rrates"
        bd = failed_labels(va, ["independent checker model: exp action: invented gas link",
                                "local figure and wording check: highlight 2 why direction: wrong"])
        assert bd == {"exp action", "highlight 2 why"}, "failing lines not found: %s" % bd
        mg = merge(va, vb, bd)
        assert mg["profiles"]["exp"]["a"] == vb["profiles"]["exp"]["a"] and mg["highlights"][1]["why"] == "W2", "fix not taken"
        assert mg["profiles"]["cash"]["a"] == "acash" and mg["highlights"][0]["why"] == "w1" and mg["rows"] == va["rows"], "passing line changed"
        assert failed_labels(va, ["the draft reply was not valid JSON"]) is None, "an unplaced problem must redraft all"
        assert failed_labels(va, ["local figure and wording check: imp needs exactly 3 points"]) >= {"imp action", "imp point 1"}
        assert direction_check("Yen payments got cheaper in riyal.", {"JPY": "dearer"}), "dearer case missed"
        assert not direction_check("Yen payments got cheaper in riyal.", {"JPY": "cheaper"}), "cheaper case rejected"
        for k, x in fx_directions(d.date()).items():
            pr = next(r for r, (c, _) in FX_CCY.items() if c == x["ccy"])
            assert (x["dir"] == "cheaper") == (("+" in x["text"]) if FX_CCY[pr][1] else (" down " in x["text"])), "direction fact wrong: " + x["text"]
        print("markets top selftest: %d facts, prompt %d chars, %d highlight candidates" % (len(fx), len(p), len(cands)))
        for c in cands:
            print("  %-6s %-13s %.2f lead %s, members %s" % (c["id"], c["tag"], c["score"], c["lead"], ", ".join(c["members"])))
        return 0
    if a.reorder:
        v = reorder_file(d.date())
        if v:
            fx = facts()
            fx.update(candidates(d.date())[2])
            bad = local_check(v, fx)
            if bad:
                print("markets top: reorder failed the local check: " + "; ".join(bad))
                return 1
            with open(OUT, "w", encoding="utf-8") as fh:
                json.dump(v, fh, indent=1, ensure_ascii=False)
                fh.write("\n")
        print("markets top: highlights order: " + ", ".join(h["group"] for h in (v or {}).get("highlights", [])))
        return 0
    if not ON:
        return declined("Switched off by the repository variable BRIEF_MK2_VIEW")
    if not os.environ.get("OPENROUTER_API_KEY", "").strip():
        return declined("OPENROUTER_API_KEY is not set for this step")
    left = g.credit_left()
    if left is not None and left < g.CREDIT_STOP:
        return declined("Only $%.2f OpenRouter credit left (stop level $%.2f)" % (left, g.CREDIT_STOP))
    start = g.COST["usd"]
    cands, rows, extra = candidates(d.date())
    print("markets top: %d highlight candidate%s: %s" % (len(cands), "" if len(cands) == 1 else "s",
          "; ".join("%s %.2f" % (c["id"], c["score"]) for c in cands) or "none (quiet day)"))
    try:
        v, problems = build(human(d), cands, extra)
    except Exception as e:
        print("markets top: cost $%.4f" % (g.COST["usd"] - start))
        return declined("Stopped by an error: %s: %s" % (type(e).__name__, str(e)[:400]))
    print("markets top: cost $%.4f" % (g.COST["usd"] - start))
    if not v:
        return declined("All %d drafts failed the checks: " % DRAFTS + "" + "; ".join(problems)[:700])
    try:
        mk_asof = json.load(open(g.MARKETS_JSON, encoding="utf-8")).get("generated_utc")
    except Exception:
        mk_asof = None
    v["quiet"] = not v.get("highlights")
    v["highlight_scores"] = [{"id": r["id"], "score": r["score"], "basis": r["basis"]} for r in rows]
    log = [e for e in lead_log() if e["date"] != d.date().isoformat()]
    if cands:
        log.append({"date": d.date().isoformat(), "group": cands[0]["id"], "score": cands[0]["score"],
                    "policy_date": cands[0]["event_date"], "data_date": cands[0]["date"]})
    v["lead_log"] = sorted(log, key=lambda e: e["date"])[-42:]
    v.update({"date": d.date().isoformat(), "written_from": human(d), "generated_utc":
              datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).replace(microsecond=0).isoformat() + "Z", "data_asof_utc": mk_asof,
              "note": "AI generated from the official figures on the Markets page, checked by a second model, "
                      "not reviewed by hand. Not investment advice."})
    if a.dry_run:
        print(json.dumps(v, indent=1, ensure_ascii=False))
        return 0
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(v, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print("markets top: published for %s" % v["written_from"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
