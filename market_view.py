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

The Qatar equities view and the riyal row are hand maintained and are not written here.
Never fails the daily briefing: the workflow runs it with continue-on-error.
Run by hand:  python market_view.py              (needs OPENROUTER_API_KEY)
              python market_view.py --dry-run    (prints the result; writes nothing)
              python market_view.py --selftest   (builds the prompt; no API call)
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
    f["qar_peg"] = {"text": "Qatari riyal fixed at 3.64 to the US dollar", "name": "", "url": ""}
    return f


def prompt(fx, date_human, fixes=None):
    lst = "\n".join("[%s] %s" % (k, v["text"]) for k, v in fx.items())
    p = ("You write the top of the Markets page for The AI Treasurer, read by CFOs and group treasurers, many in the "
         "Gulf. Today is %s. Use ONLY the facts below. Every figure you write must appear in a fact exactly as written "
         "there (you may round a rate to two decimals or a price to the dollar); do not calculate new numbers. Write "
         "dates as '4 Dec', never as 2026-12-04.\n\n"
         "Write:\n"
         "1. headline: 5 to 12 words, the state of rates, the dollar and crude in one line (for example 'Rates rising, "
         "the dollar firmer, crude near $95.'). End with a full stop.\n"
         "2. rows: four factual summaries, 12 to 40 words each, no advice:\n"
         "   rates = the latest central bank decisions (Fed, ECB, BoE, RBI, QCB) with size and date of the last move;\n"
         "   currencies = how the dollar moved against the listed currencies since the date shown in the facts;\n"
         "   crude = latest Brent price and date, against the peak and the pre war level;\n"
         "   qatar = the QCB repo rate against SOFR, with the gap in basis points only if both figures are given.\n"
         "3. profiles: for each reader view give a = the one action this week (8 to 22 words, a plain instruction: "
         "check, list, compare, move, confirm) and pts = exactly 3 short supporting points (6 to 24 words each, at "
         "least one with a figure from the facts). Views:\n"
         "   cash = a company holding surplus cash;\n"
         "   exp = an energy exporter earning dollars from crude or gas;\n"
         "   imp = an energy importer paying for fuel and imports in foreign currency.\n\n"
         "RULES: commentary, not a forecast. Never recommend a named product, a trade, or buying or selling a security. "
         "Not investment advice. Neutral about every central bank; nothing negative toward Qatar, QatarEnergy or Woqod "
         "(the QCB and the riyal peg may be mentioned factually). Brand voice, no personal name. No dashes or hyphens "
         "in the text (write 'pre war', 'year to date'). " % date_human) + g.CLARITY + "\n" + g.STYLE + (
         "\n\nReturn STRICT JSON only: {\"headline\": \"...\", \"rows\": {\"rates\": \"...\", \"currencies\": \"...\", "
         "\"crude\": \"...\", \"qatar\": \"...\"}, \"profiles\": {\"cash\": {\"a\": \"...\", \"pts\": [\"...\", \"...\", "
         "\"...\"]}, \"exp\": {...}, \"imp\": {...}}}\n\nFACTS:\n" + lst)
    if fixes:
        p += "\n\nYOUR PREVIOUS DRAFT FAILED THE CHECK: %s. Fix every problem." % fixes
    return p


def shape(data):
    rows = data.get("rows") or {}
    prof = data.get("profiles") or {}
    return {"headline": clean(data.get("headline")),
            "rows": {k: clean(rows.get(k)) for k in ROWS},
            "profiles": {k: {"a": clean((prof.get(k) or {}).get("a")),
                             "pts": [clean(x) for x in ((prof.get(k) or {}).get("pts") or [])]} for k in PROFILES}}


def texts(v):
    out = [("headline", v["headline"])] + [("row " + k, v["rows"][k]) for k in ROWS]
    for k in PROFILES:
        out.append(("%s action" % k, v["profiles"][k]["a"]))
        out += [("%s point %d" % (k, i), t) for i, t in enumerate(v["profiles"][k]["pts"], 1)]
    return out


def local_check(v, fx):
    allowed = g._nums(" ".join(x["text"] for x in fx.values()).replace("+", " ").replace("-", " "))
    allowed |= {"2026", "2027", "1", "2", "3", "4", "5"}
    for x in list(allowed):  # rounding is allowed: $91.44 may read "$91", 2.445% may read "2.45%"
        try:
            allowed |= {str(int(float(x))), str(round(float(x))), "%.2f" % float(x), "%.1f" % float(x)}
        except ValueError:
            pass
    lim = {"headline": (5, 12), "row": (12, 40), "action": (8, 22), "point": (6, 24)}
    out = []
    for k in PROFILES:
        if len(v["profiles"][k]["pts"]) != 3:
            out.append("%s needs exactly 3 points" % k)
    for label, t in texts(v):
        if not t:
            out.append("%s is empty" % label)
            continue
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
        hits = g._lint([t])
        if hits:
            out.append("%s banned phrases: %s" % (label, ", ".join(hits)))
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
         "QatarEnergy or Woqod; (5) action lines are plain and precise, in everyday words.\n"
         "Return STRICT JSON only: {\"checks\": [{\"n\": 1, \"pass\": true, \"reasons\": \"\"}]}, one entry per line, "
         "with a short specific reason for every fail.\n\nFACTS:\n%s\n\nLINES:\n%s" % (lst, body))
    data = g._json(g._ask(p, CHECK_MODEL, max_tokens=4000, search=False), "markets top check")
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


def build(date_human):
    fx = facts()
    if len(fx) < 10:
        raise ValueError("too few market facts (%d)" % len(fx))
    fixes = None
    for attempt in range(2):  # one redraft at most, to keep the daily cost low
        v = shape(g._json(g._ask(prompt(fx, date_human, fixes), DRAFT_MODEL, max_tokens=3000, search=False), "markets top"))
        problems = local_check(v, fx) or model_check(v, fx)
        if not problems:
            return v, []
        print("markets top: %s (%s)" % ("redraft" if attempt == 0 else "not published", "; ".join(problems)[:500]))
        fixes = "; ".join(problems)
    return None, problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    d = now_doha()
    if a.selftest:
        fx = facts()
        p = prompt(fx, human(d))
        assert len(fx) >= 10 and "FACTS:" in p, "prompt did not build"
        print("markets top selftest: %d facts, prompt %d chars" % (len(fx), len(p)))
        return 0
    if not ON:
        print("markets top: switched off (BRIEF_MK2_VIEW=off); file left as it is")
        return 0
    left = g.credit_left()
    if left is not None and left < g.CREDIT_STOP:
        print("markets top: only $%.2f OpenRouter credit left; skipped, file left as it is" % left)
        return 0
    start = g.COST["usd"]
    try:
        v, problems = build(human(d))
    except Exception as e:
        print("markets top: stopped (%s); file left as it is" % str(e)[:300])
        return 0
    print("markets top: cost $%.4f" % (g.COST["usd"] - start))
    if not v:
        return 0
    try:
        mk_asof = json.load(open(g.MARKETS_JSON, encoding="utf-8")).get("generated_utc")
    except Exception:
        mk_asof = None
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
