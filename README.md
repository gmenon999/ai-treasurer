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

## Market view
Five short points of commentary sit directly under the Markets heading. `generate.py`
writes them each morning from the official figures in `data/markets.json` (with
four-week changes from `data/market_history.json`) and the day's Markets & Risk
news. Every point cites its sources; any figure not in a cited fact fails a local
check, then an independent model checks the rest. One redraft; if it still fails,
the block is left out and Markets publishes as normal. Switch off with the
repository variable `BRIEF_MARKET_VIEW=off`. Result and cost are logged in
`editions/takes-log.json`.

## Publishing
Netlify is linked to this repo's `main` branch and republishes on every push,
so pushing is publishing. A new briefing edition is added each day and committed
here; the archive keeps the current month's editions.

## Notes on sources
The briefing links to third-party publishers and summarises each item in its own
words; it does not reproduce source articles. Figures are as reported on the
dates shown and are not live market data. Nothing here is financial or
professional advice.


## Market view lock

The Markets page Market view is locked as of 9 October 2026 (git tag and branch `market-view-v1`, `market-view-v1-locked`). That covers the layout, the headline and key figures strip, the chart under each point, the AI Treasurer view panels, the crude oil decision map with the Hormuz chart, and the Qatar section. On 9 October 2026, at Gopu's explicit instruction, the crude oil decision map gained a Crude importer / Crude exporter switch (data/markets_extra.json, `exporter` block on each card); the earlier version is the `market-view-v1` tag.
No design or code changes without the owner's explicit instruction. On 29 November 2026, at Gopu's explicit instruction, the Hormuz chart's data (the `hormuz` block of data/markets_extra.json) is refreshed every day by `hormuz.py` in the daily workflow: it adds only Brent prices and strait events it can confirm on the source page, and leaves the chart untouched when nothing new is found. Only the daily content (the five points, their views, and the data files) is generated and refreshed. To restore the locked version: `git checkout market-view-v1-locked -- edition_template.html index.html`.
