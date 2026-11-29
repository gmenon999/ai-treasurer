# The AI Treasurer

Source for **theaitreasurer.com** — a plain-English perspective on AI, automation
and control in corporate Treasury, by Gopakumar Menon, CA, CPA, CTP.

## Structure
- `edition_template.html` — the homepage design (editorial grid, briefing,
  framework, articles, Get in Touch). `generate.py` fills its markers every
  morning and writes `index.html`, so **design changes go in the template**.
- `index.html` — the live homepage and today's edition (generated; don't hand-edit).
- `editions/` — dated archive copies plus `state.json` (edition numbering).
- `img/` — site photography (Unsplash licence; credited in the footer).
  Image rules: people in executive attire only, otherwise abstract designs or
  objects that match the subject; files are committed here, never hotlinked.
- `subscribed.html` — thank-you page for the Netlify newsletter form.
- `welcome.html` — retired earlier homepage; redirects to `/`.
- `netlify.toml` — Netlify publishes the repo root as-is (no build step).

## Markets dashboard
The Markets tab opens with a dashboard (redesigned 29 November 2026, Option A): a
headline, "Where markets stand" commentary, a profile switch (Surplus cash, Qatar
equities, Energy exporter, Energy importer) with one action, six key numbers with
sparklines, a policy rate ladder, currencies against the dollar, an interactive
weekly chart, the Crude and Hormuz timeline and a Qatar block. Figures load in the
browser from `data/markets.json`, `market_history.json`, `policy_history.json` and
`markets_extra.json`. The headline, commentary, profile texts and Qatar equities
month to date and year to date lines are written into `index.html` and
`edition_template.html` and are updated by hand until a daily step is added. The
older charts, crude map and live ticker sit in a folded section below.

The five point Market view was removed at Gopu's instruction on 29 November 2026.
`generate.py` no longer writes it and the daily check for it is off; setting the
repository variable `BRIEF_MARKET_VIEW=on` turns both back on, but the page no
longer has a slot for it.

## Publishing
Netlify is linked to this repo's `main` branch and republishes on every push,
so pushing is publishing. A new briefing edition is added each day and committed
here; the archive keeps the current month's editions.

## Notes on sources
The briefing links to third-party publishers and summarises each item in its own
words; it does not reproduce source articles. Figures are as reported on the
dates shown and are not live market data. Nothing here is financial or
professional advice.


## Markets design history

The Market view lock of 9 October 2026 (git tag and branch `market-view-v1`,
`market-view-v1-locked`) is superseded: on 29 November 2026, at Gopu's explicit
instruction, the Markets tab was redesigned as the dashboard above and the Market
view was removed. The dashboard as published is tagged `markets-dashboard-v1`.
No design changes to the Markets tab without the owner's explicit instruction.
The Hormuz data (the `hormuz` block of data/markets_extra.json) is refreshed every
day by `hormuz.py` in the daily workflow and feeds the Crude and Hormuz timeline.
To see the earlier locked version: `git checkout market-view-v1-locked -- edition_template.html index.html`.
