"""Keep the Qatar block of data/markets_extra.json in step with the live figures (owner, 21 Dec 2026).

The Qatar card on Markets and the Qatar section under Charts used to read hand-kept figures that were last
updated on 9 Oct 2026, so they showed QCB rates two decisions old. This module rebuilds that block on every
Markets refresh from the files that are kept current:
  - QCB deposit / repo / lending: the "qcb" row of markets.json (from data/policy_rates.json)
  - SOFR and the Fed range: markets.json
  - QE Index close, day change and market cap: data/qatar_equities.json (QE tracker)
No AI and no new sources: every figure and link is copied from those files. Fails safe: on any missing input it
leaves the block as it was and says why. Run alone with: python qatar_sync.py
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
EXTRA = os.path.join(DATA, "markets_extra.json")
MARKETS = os.path.join(DATA, "markets.json")
QE = os.path.join(DATA, "qatar_equities.json")
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def nums(v):
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(v or ""))]


def dmy(iso):
    y, m, d = iso[:10].split("-")
    return "%d %s %s" % (int(d), MON[int(m) - 1], y)


def build(mk, qe):
    """Return the new Qatar block, or raise ValueError naming what is missing."""
    pol = {r.get("id"): r for r in mk.get("policy") or []}
    mon = {r.get("id"): r for r in mk.get("money") or []}
    q, fed, sofr = pol.get("qcb"), pol.get("fed"), mon.get("sofr")
    if not q or len(nums(q.get("value"))) != 3:
        raise ValueError("QCB row missing or not 'deposit / repo / lending'")
    if not fed or len(nums(fed.get("value"))) != 2 or not sofr or not nums(sofr.get("value")):
        raise ValueError("Fed range or SOFR missing")
    if not qe.get("close") or not qe.get("asof"):
        raise ValueError("QE close missing")
    dep, repo, lend = nums(q["value"])
    flo, fhi = sorted(nums(fed["value"]))
    sv = nums(sofr["value"])[0]
    qd = q.get("since") or q.get("asof")
    qsrc = {"source_name": q.get("source_name"), "source_url": q.get("source_url")}
    rates = [
        dict(id="qcb_lend", label="QCB lending rate", value=lend, group="qcb", asof=qd, **qsrc),
        dict(id="qcb_repo", label="QCB repo rate", value=repo, group="qcb", asof=qd, **qsrc),
        dict(id="qcb_dep", label="QCB deposit rate", value=dep, group="qcb", asof=qd, **qsrc),
        dict(id="sofr", label="SOFR", value=sv, group="usd", asof=sofr.get("asof"),
             source_name=sofr.get("source_name"), source_url=sofr.get("source_url")),
        dict(id="fed", label="Fed target range", value=fhi, low=flo, group="usd", asof=fed.get("since") or fed.get("asof"),
             source_name=fed.get("source_name"), source_url=fed.get("source_url")),
    ]
    src = (qe.get("sources") or [{}])[0]
    eq = [dict(id="idx", label="QE Index close", value="{:,.2f}".format(float(qe["close"])), asof=qe["asof"])]
    if qe.get("day_change_pct") is not None:
        eq.append(dict(id="chg", label="Day change", value="%+.2f%%" % float(qe["day_change_pct"]), asof=qe["asof"]))
    if qe.get("market_cap_bn"):
        eq.append(dict(id="cap", label="Market capitalisation", value="QR %.1fbn" % float(qe["market_cap_bn"]),
                       asof=qe.get("market_cap_date") or qe["asof"]))
    for e in eq:
        e.update(source_name=src.get("name"), source_url=src.get("url"))
    above = [n for n, v in (("SOFR", sv), ("the top of the Fed range", fhi)) if dep > v]
    head = ("QCB deposit rate %.2f%% sits above %s" % (dep, " and ".join(above))) if above else \
           ("QCB deposit rate %.2f%% against SOFR %.2f%% and the Fed range %.2f to %.2f%%" % (dep, sv, flo, fhi))
    return {"asof": max(x for x in (qd, qe["asof"], sofr.get("asof") or "") if x),
            "head": head, "rates": rates, "equities": eq, "turnover": [], "points": [],
            "synced_from": "markets.json (QCB, Fed, SOFR) and qatar_equities.json (QE Index); rebuilt by qatar_sync.py"}


def sync(mk=None):
    """Rewrite the Qatar block when it changed. Returns a one-line message."""
    try:
        mk = mk if mk is not None else json.load(open(MARKETS, encoding="utf-8"))
        qe = json.load(open(QE, encoding="utf-8"))
        ex = json.load(open(EXTRA, encoding="utf-8"))
        new = build(mk, qe)
    except Exception as e:
        return "qatar sync: left as is (%s)" % e
    if ex.get("qatar") == new:
        return "qatar sync: no change"
    ex["qatar"] = new
    tmp = EXTRA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(ex, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    os.replace(tmp, EXTRA)
    return "qatar sync: QCB %s, QE %s on %s" % ("/".join("%.2f" % r["value"] for r in new["rates"][2::-1]),
                                               new["equities"][0]["value"], dmy(new["equities"][0]["asof"]))


if __name__ == "__main__":
    print(sync())
