#!/usr/bin/env python3
"""Build The AI Treasurer Insights from one list: data/insights.json.

Run after adding or editing an article entry:
    python3 insights.py            # rebuild everything
    python3 insights.py --check    # validate only, change nothing (used by CI)

It rewrites only the marked regions it owns:
  * Home Spotlight strip (every article) between SPOTLIGHT markers in edition_template.html and index.html
    (the separate Home Insights cards section was removed on 27 Nov 2026; home_cards() is kept but unused)
  * /insights/index.html (the full list) and /insights/feed.xml (RSS)
  * Insights URLs between INSIGHTS-SITEMAP markers in sitemap.xml
Article pages themselves are hand-written under /articles/<slug>/index.html.
"""
import datetime as dt
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "insights.json")
SITE = "https://theaitreasurer.com"
HOME_FILES = ("edition_template.html", "index.html")
HOME_START, HOME_END = "<!--INSIGHTS-HOME-START-->", "<!--INSIGHTS-HOME-END-->"
SPOT_START, SPOT_END = "<!--SPOTLIGHT-START-->", "<!--SPOTLIGHT-END-->"
# Spotlight topic icons (desktop only; owner 27 Nov 2026). One per topic, so new articles need no new art.
TOPIC_ICONS = {
    'AI and automation': '<svg viewBox="0 0 24 24"><g stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round"><circle cx="5" cy="6" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="12" cy="18" r="2"/><circle cx="12" cy="10" r="1.6"/><path d="M6.7 7.1 10.6 9.3M17.3 7.1 13.4 9.3M12 11.6V16"/></g></svg>',
    'Controls and audit': '<svg viewBox="0 0 24 24"><g stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 19 6v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z"/><path d="m8.8 12.2 2.3 2.3 4.3-4.6"/></g></svg>',
    'Cash and liquidity': '<svg viewBox="0 0 24 24"><g stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3c3 4 6 7.2 6 10.5A6 6 0 0 1 6 13.5C6 10.2 9 7 12 3z"/><path d="M9.5 14.5a2.6 2.6 0 0 0 2.5 2.2"/></g></svg>',
    'Payments': '<svg viewBox="0 0 24 24"><g stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="6" width="18" height="12" rx="1.5"/><path d="M3 10h18M7 14.5h4"/></g></svg>',
    'FX and risk': '<svg viewBox="0 0 24 24"><g stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h13l-3-3M20 16H7l3 3"/></g></svg>',
    'Finance leadership': '<svg viewBox="0 0 24 24"><g stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8.5"/><path d="m15.5 8.5-2 5-5 2 2-5z"/></g></svg>',
    'Treasury operations': '<svg viewBox="0 0 24 24"><g stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9.5 12 4l9 5.5M4.5 20h15M6.5 11v6.5M10 11v6.5M14 11v6.5M17.5 11v6.5"/></g></svg>',
}
MAP_START, MAP_END = "<!--INSIGHTS-SITEMAP-START-->", "<!--INSIGHTS-SITEMAP-END-->"
HOME_CARDS = 3

e = lambda s: html.escape(str(s), quote=True)


def load():
    doc = json.load(open(DATA, encoding="utf-8"))
    topics, arts, errs = doc["topics"], doc["articles"], []
    seen = set()
    for a in arts:
        for k in ("slug", "title", "summary", "date", "topic", "minutes"):
            if not a.get(k):
                errs.append("%s: missing %s" % (a.get("slug", "?"), k))
        if a.get("slug") in seen:
            errs.append("%s: duplicate slug" % a["slug"])
        seen.add(a.get("slug"))
        if a.get("topic") not in topics:
            errs.append("%s: topic %r is not in the topic list" % (a.get("slug"), a.get("topic")))
        try:
            a["_d"] = dt.date.fromisoformat(a["date"])
        except Exception:
            errs.append("%s: date must be YYYY-MM-DD" % a.get("slug"))
        if not os.path.isfile(os.path.join(HERE, "articles", str(a.get("slug")), "index.html")):
            errs.append("%s: articles/%s/index.html not found" % (a.get("slug"), a.get("slug")))
    if errs:
        sys.exit("insights.json problems:\n  " + "\n  ".join(errs))
    return sorted(arts, key=lambda a: (a["_d"], a["slug"]), reverse=True)


# ---- Shared site header and menu, same look as the Home page tabs ----
HEAD_START, HEAD_END = "<!--SITE-HEADER-START-->", "<!--SITE-HEADER-END-->"
CSS_START, CSS_END = "/*SITE-HEADER-CSS-START*/", "/*SITE-HEADER-CSS-END*/"
MENU = [("/", "Home"), ("/insights/", "Insights"), ("/#agentic", "Agentic Automation"), ("/#controls", "AI Controls"),
        ("/#briefing", "Treasury Today"), ("/#markets", "Markets"), ("/#about", "About")]

HEADER_CSS = """
  .sh-band { background: #0D1A2C; color: #FFFFFF; border-bottom: 1px solid rgba(255,255,255,0.08); font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
  .sh-wrap { max-width: 1240px; margin: 0 auto; padding: 16px 20px; display: flex; justify-content: space-between; align-items: center; gap: 16px; }
  .sh-mark { font-family: Charter, "Bitstream Charter", "Sitka Text", Cambria, Georgia, serif; font-size: 22px; color: #FFFFFF; text-decoration: none; display: inline-flex; align-items: center; gap: 10px; line-height: 1.2; }
  .sh-mark svg { width: 32px; height: 32px; flex: none; }
  .sh-cta { color: #0D1A2C; background: #E9CB85; padding: 8px 14px; font-weight: 700; font-size: 14px; text-decoration: none; white-space: nowrap; }
  .sh-cta:hover { background: #FFFFFF; }
  .secnav { position: sticky; top: 0; z-index: 20; background: #0D1A2C; border-bottom: 1px solid rgba(255,255,255,0.12); box-shadow: 0 6px 18px rgba(5,20,36,0.18); font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
  .sn-wrap { max-width: 1240px; margin: 0 auto; padding: 0 20px; display: flex; gap: 30px; overflow-x: auto; scrollbar-width: none; -webkit-overflow-scrolling: touch; }
  .sn-wrap::-webkit-scrollbar { display: none; }
  .secnav a { flex: none; display: block; height: 50px; line-height: 50px; font-size: 12.5px; font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase; color: #C9D2DE; text-decoration: none; border-bottom: 3px solid transparent; white-space: nowrap; }
  .secnav a:hover { color: #FFFFFF; }
  .secnav a[aria-current="page"] { color: #FFFFFF; border-bottom-color: #B08D3C; }
  .sn-arrow { display: none; position: absolute; top: 0; bottom: 0; width: 52px; border: 0; padding: 0; cursor: pointer; color: #E9CB85; align-items: center; }
  .sn-arrow svg { width: 22px; height: 22px; }
  .sn-arrow.next { right: 0; justify-content: flex-end; padding-right: 12px; background: linear-gradient(90deg, rgba(13,26,44,0) 0%, #0D1A2C 45%); }
  .sn-arrow.prev { left: 0; justify-content: flex-start; padding-left: 10px; background: linear-gradient(270deg, rgba(13,26,44,0) 0%, #0D1A2C 45%); }
  .secnav.can-next .sn-arrow.next, .secnav.can-prev .sn-arrow.prev { display: flex; }
  @media (max-width: 720px) {
    .sh-wrap { padding: 12px 20px; gap: 10px; }
    .sh-mark { font-size: 18px; min-width: 0; }
    .sh-mark svg { width: 30px; height: 30px; }
    .sh-cta { font-size: 13px; padding: 8px 11px; }
    .sn-wrap { gap: 20px; padding-right: 36px; }
    .secnav a { font-size: 11.5px; letter-spacing: 0.06em; }
  }

    /* Bottom tab bar on phones (owner, 29 Nov 2026), LinkedIn pattern: full width, five sections plus Today (Treasury Today, Markets); About is its own tab again (owner, 30 Nov 2026); a line marks the current tab. */
  .tabbar, .tb-more { display: none; }
  @media (max-width: 720px) {
    .tabbar { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); position: fixed; left: 0; right: 0; bottom: 0; z-index: 30; background: #0D1A2C; border-top: 1px solid rgba(255,255,255,0.14); box-shadow: 0 -6px 18px rgba(5,20,36,0.22); padding: 0 max(6px, env(safe-area-inset-left, 0px)) max(14px, env(safe-area-inset-bottom, 0px)); }
    .tabbar a, .tabbar button { appearance: none; border: 0; background: none; cursor: pointer; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; min-height: 66px; color: #AEBBCC; text-decoration: none; font: 600 12px/1.1 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; -webkit-tap-highlight-color: transparent; box-shadow: inset 0 3px 0 transparent; }
    .tabbar svg, .tb-more svg { width: 26px; height: 26px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
    .tabbar a, .tabbar button { touch-action: manipulation; -webkit-tap-highlight-color: transparent; }
    .tabbar a[aria-current], .tabbar button[data-on] { color: #FFFFFF; box-shadow: inset 0 3px 0 #D9B867; }
    .tabbar a[aria-current] svg, .tabbar button[data-on] svg { stroke: #D9B867; }
    .tb-more:not([hidden]) { display: block; position: fixed; left: 0; right: 0; bottom: calc(66px + max(14px, env(safe-area-inset-bottom, 0px))); z-index: 31; background: #0D1A2C; border-top: 1px solid rgba(217,184,103,0.45); box-shadow: 0 -10px 24px rgba(5,20,36,0.4); padding: 6px 20px 8px; }
    .tb-more a { display: flex; align-items: center; gap: 14px; min-height: 58px; color: #FFFFFF; text-decoration: none; font: 600 17px/1.2 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; border-bottom: 1px solid rgba(255,255,255,0.08); }
    .tb-more a:last-child { border-bottom: 0; }
    .tb-more a svg { stroke: #D9B867; }
    .tb-more a[aria-current] { box-shadow: inset 3px 0 0 #B08D3C; padding-left: 12px; }
    /* More stands out (owner, 29 Nov 2026): plain like the other tabs, so gold keeps meaning 'you are here'; a gold dot each day until opened, and a one-time hint. */
    .tabbar .tb-more-btn { position: relative; }
    .tabbar a.tb-press { color: #FFFFFF; box-shadow: inset 0 3px 0 #D9B867; }
    .tabbar a.tb-press svg { stroke: #D9B867; }
    .tb-more-h { margin: 6px 0 2px; font: 700 12px/1.2 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; letter-spacing: 0.1em; text-transform: uppercase; color: #D9B867; }
    .tb-date:not(:empty)::before { content: " \\00B7 "; }
    .tb-dot { position: absolute; top: 10px; left: calc(50% + 10px); width: 10px; height: 10px; border-radius: 50%; background: #E9CB85; box-shadow: 0 0 0 2px #0D1A2C; }
    .tb-dot[hidden] { display: none; }
    .tb-hint { position: fixed; right: 10px; bottom: calc(76px + max(14px, env(safe-area-inset-bottom, 0px))); z-index: 32; max-width: 240px; border: 0; border-radius: 12px; padding: 12px 14px; background: #E9CB85; color: #0D1A2C; font: 600 14px/1.35 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; text-align: left; box-shadow: 0 8px 24px rgba(5,20,36,0.45); cursor: pointer; }
    .tb-hint::after { content: ""; position: absolute; right: 28px; bottom: -7px; border: 7px solid transparent; border-bottom: 0; border-top-color: #E9CB85; }
    body { padding-bottom: calc(80px + env(safe-area-inset-bottom, 0px)); }
    /* The bottom bar (four tabs plus More) covers every section, so the top Menu row is hidden on phones to give the first screen its room back (owner, 29 Nov 2026). */
    .secnav { display: none; }
    /* With the menu row hidden, frozen bars (briefing topics, Agents jump bar) pin to the very top: no strip of moving text above them (owner, 29 Nov 2026). */
    :root { --secnav-h: 0px; }
    html body .tabs { top: 0; }
  }
  /* Menu that reads as a menu (owner feedback, 28 Nov 2026): larger sentence-case items on desktop; a labelled Menu button on phones. */
  .secnav a { font-size: 15px; font-weight: 600; letter-spacing: 0; text-transform: none; color: #DCE3EC; padding: 0 12px; border-radius: 0; }
  .secnav a:hover { color: #FFFFFF; background: rgba(255,255,255,0.07); }
  .secnav .sn-wrap { gap: 4px; }
  .sn-toggle { display: none; }
  /* Desktop menu sized for a large screen (owner, 29 Nov 2026). */
  @media (min-width: 900px) {
    :root { --secnav-h: 58px; }
    .secnav a { font-size: 17px; padding: 0 16px; height: 58px; line-height: 58px; }
    .secnav .wrap, .secnav .sn-wrap { gap: 14px; }
    .secnav a { color: #EEF2F7; }
  }
  @media (max-width: 720px) {
    .secnav .sn-wrap { display: none; }
    .secnav .secnav-arrow, .secnav .sn-arrow { display: none !important; }
    .sn-toggle { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 52px; padding: 0 20px; border: 0; background: transparent; color: #FFFFFF; font: 700 16px/1 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; cursor: pointer; text-align: left; }
    .sn-pill { display: inline-flex; align-items: center; gap: 10px; padding: 9px 16px 9px 12px; border: 1.5px solid #D9B867; border-radius: 999px; }
    .sn-burger { display: inline-flex; flex-direction: column; gap: 4px; width: 18px; }
    .sn-burger i { display: block; height: 2px; background: #D9B867; border-radius: 2px; transition: transform .2s, opacity .2s; }
    .sn-cur { margin-left: auto; font-weight: 500; font-size: 14px; color: #C9D2DE; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .secnav.open .sn-wrap { display: flex; flex-direction: column; gap: 0; overflow: visible; padding: 4px 20px 14px; border-top: 1px solid rgba(255,255,255,0.12); }
    .secnav.open .sn-wrap a { height: auto; line-height: 1.3; padding: 15px 4px; font-size: 17px; border-bottom: 1px solid rgba(255,255,255,0.08); }
    .secnav.open .sn-wrap a:last-child { border-bottom: 0; }
    .secnav.open .sn-wrap a[aria-current="page"] { color: #FFFFFF; border-left: 3px solid #B08D3C; padding-left: 12px; }
  }
"""


TABS = [('Home', '/'), ('Insights', '/insights/'), ('Agents', '/#agentic'), ('Controls', '/#controls')]
TAB_ICONS = {'Markets': '<path d="M4 19h16"/><path d="M5 15l4-4 3 3 6-7"/><path d="M15 7h3v3"/>', 'Home': '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>', 'Insights': '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h4"/>', 'Agents': '<circle cx="12" cy="5" r="2.2"/><circle cx="5" cy="18" r="2.2"/><circle cx="19" cy="18" r="2.2"/><path d="M12 7.2v4.3M12 11.5l-5.6 4.7M12 11.5l5.6 4.7"/>', 'Controls': '<path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6z"/><path d="M8.8 12.2l2.2 2.2 4.2-4.4"/>', 'Today': '<path d="M4 5h12v13a2 2 0 0 0 2 2H6a2 2 0 0 1-2-2z"/><path d="M16 9h4v9a2 2 0 0 1-4 0"/><path d="M7.5 9h5M7.5 12.5h5M7.5 16h3.5"/>'}


MORE_JS = "<script>\n/* Bottom bar: mirror the current section from the menu; More opens Treasury Today, Markets and About. */\n(function(){\n  var bar = document.querySelector('.tabbar'), sheet = document.getElementById('tb-more'), btn = bar && bar.querySelector('.tb-more-btn'), list = document.getElementById('sn-list');\n  if (!bar || !sheet || !btn) return;\n  function key(h){ h = (h || '').replace(/^\\//, ''); return h === '' ? '#top' : h; }\n  function open(on){ sheet.hidden = !on; btn.setAttribute('aria-expanded', on ? 'true' : 'false'); }\n  function sync(){\n    if (!list) return;\n    var a = list.querySelector('a[aria-current]'), k = a ? key(a.getAttribute('href')) : '', inMore = false;\n    bar.querySelectorAll('a').forEach(function(t){ if (key(t.getAttribute('href')) === k) t.setAttribute('aria-current', 'page'); else t.removeAttribute('aria-current'); });\n    sheet.querySelectorAll('a').forEach(function(t){ if (key(t.getAttribute('href')) === k) { t.setAttribute('aria-current', 'page'); inMore = true; } else t.removeAttribute('aria-current'); });\n    if (inMore) btn.setAttribute('data-on', ''); else btn.removeAttribute('data-on');\n  }\n  btn.addEventListener('click', function(){ open(sheet.hidden); });\n  // Window capture: the section-view script stops in-page link clicks at document level.\n  window.addEventListener('click', function(e){\n    if (sheet.hidden) return;\n    var t = e.target;\n    if (t.closest && t.closest('#tb-more a')) { open(false); return; }\n    if (!sheet.contains(t) && !btn.contains(t)) open(false);\n  }, true);\n  document.addEventListener('keydown', function(e){ if (e.key === 'Escape' && !sheet.hidden) { open(false); btn.focus(); } });\n  window.addEventListener('popstate', function(){ open(false); });\n  if (list && 'MutationObserver' in window) new MutationObserver(sync).observe(list, { subtree: true, attributes: true, attributeFilter: ['aria-current'] });\n  sync();\n})();\n</script>\n"

MORE_HINT_JS = "<script>\n/* Today tab: a gold dot each day until opened (a new briefing is published daily), and no pop-up hint (owner removed it); formerly a one-time hint on a reader's first visit. */\n(function(){\n  var btn = document.querySelector('.tb-more-btn'); if (!btn || !window.matchMedia || !window.matchMedia('(max-width: 720px)').matches) return;\n  var d = new Date(), today = d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate();\n  function get(k){ try { return localStorage.getItem(k); } catch (e) { return '1'; } }\n  function put(k, v){ try { localStorage.setItem(k, v); } catch (e) {} }\n  var dot = document.createElement('span'); dot.className = 'tb-dot'; dot.setAttribute('aria-hidden', 'true');\n  dot.hidden = get('ait-more-seen') === today; btn.appendChild(dot);\n  var dl = document.querySelector(\'.tb-date\'); if (dl) { try { dl.textContent = new Date().toLocaleDateString(\'en-GB\', { day: \'numeric\', month: \'short\' }); } catch (e) {} }\n  var hint = null;\n  function dropHint(){ if (hint) { hint.remove(); hint = null; } put('ait-more-hint', '1'); }\n  btn.addEventListener('click', function(){ dot.hidden = true; put('ait-more-seen', today); dropHint(); });\n})();\n</script>\n"
SPEED_JS = "<script>\n/* Faster tab switches (owner, 29 Nov 2026): the tapped tab lights up at once, and the other page\n   (Home or Insights) is fetched quietly in the background so opening it is quicker. */\n(function(){\n  var bar = document.querySelector('.tabbar'); if (!bar) return;\n  bar.addEventListener('pointerdown', function(e){\n    var a = e.target.closest && e.target.closest('a'); if (!a || (a.getAttribute('href') || '').charAt(0) === '#') return;\n    bar.querySelectorAll('a').forEach(function(t){ t.classList.toggle('tb-press', t === a); });\n  }, { passive: true });\n  window.addEventListener('pageshow', function(){ bar.querySelectorAll('.tb-press').forEach(function(t){ t.classList.remove('tb-press'); }); });\n  var c = navigator.connection; if (c && (c.saveData || /2g/.test(c.effectiveType || ''))) return;\n  var onHome = location.pathname === '/' || location.pathname === '/index.html';\n  var warm = {}; function get(u){ if (warm[u]) return; warm[u] = 1; try { fetch(u, { credentials: 'same-origin' }).catch(function(){}); } catch (e) {} }\n  bar.addEventListener('touchstart', function(e){ var a = e.target.closest && e.target.closest('a'); if (a && /^\\/(insights\\/)?$/.test(a.getAttribute('href') || '')) get(a.getAttribute('href')); }, { passive: true });\n  function idle(){ get(onHome ? '/insights/' : '/'); }\n  window.addEventListener('load', function(){ setTimeout(function(){ ('requestIdleCallback' in window) ? requestIdleCallback(idle, { timeout: 4000 }) : idle(); }, 1500); });\n})();\n</script>\n"

def tabbar_html(current):
    out = ['<nav class="tabbar" aria-label="Main sections">']
    for label, href in TABS:
        out.append('  <a href="%s"%s><svg viewBox="0 0 24 24" aria-hidden="true">%s</svg><span>%s</span></a>' % (href, ' aria-current="page"' if href == current else '', TAB_ICONS[label], label))
    out.append('  <button type="button" class="tb-more-btn" aria-expanded="false" aria-controls="tb-more"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12h4l2.5-6 4 12 2.5-6H21"/></svg><span>Pulse</span></button>')
    out.append('  <a href="/#about"%s><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx=\"12\" cy=\"8\" r=\"3.6\"/><path d=\"M5 20c1.2-3.7 3.9-5.6 7-5.6s5.8 1.9 7 5.6\"/></svg><span>About</span></a>' % (' aria-current="page"' if current == '/#about' else ''))
    out.append('</nav>')
    out.append('<div class="tb-more" id="tb-more" hidden>\n  <p class="tb-more-h">Pulse<span class="tb-date"></span></p>\n  <a href="/#briefing"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h12v13a2 2 0 0 0 2 2H6a2 2 0 0 1-2-2z"/><path d="M16 9h4v9a2 2 0 0 1-4 0"/><path d="M7.5 9h5M7.5 12.5h5M7.5 16h3.5"/></svg><span>Treasury Today</span></a>\n  <a href="/#markets"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19h16"/><path d="M5 15l4-4 3 3 6-7"/><path d="M15 7h3v3"/></svg><span>Markets</span></a>\n</div>')
    return '\n'.join(out) + '\n' + MORE_JS + MORE_HINT_JS + SPEED_JS


def header_html(current):
    links = "\n".join('    <a href="%s"%s>%s</a>' % (h, ' aria-current="page"' if h == current else "", t) for h, t in MENU)
    return ("""
<header class="sh-band">
  <div class="sh-wrap">
    <a class="sh-mark" href="/"><svg viewBox="0 0 100 100" aria-hidden="true"><rect width="100" height="100" rx="22" fill="#ffffff"/><polygon points="50,20 82,46 82,58 50,32 18,58 18,46" fill="#2E6AF0"/><polygon points="50,48 82,74 82,86 50,60 18,86 18,74" fill="#14263F"/></svg><span>The AI Treasurer</span></a>
    <a class="sh-cta" href="https://www.linkedin.com/in/gopakumarmenon" target="_blank" rel="noopener">Follow on LinkedIn</a>
  </div>
</header>
<nav class="secnav" aria-label="Sections">
  <button type="button" class="sn-toggle" aria-expanded="false" aria-controls="sn-list"><span class="sn-pill"><span class="sn-burger" aria-hidden="true"><i></i><i></i><i></i></span><span class="sn-word">Menu</span></span><span class="sn-cur"></span></button>
  <div class="sn-wrap" id="sn-list">
%s
  </div>
  <button type="button" class="sn-arrow prev" aria-label="Show earlier menu items"><svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="2.2"/></svg></button>
  <button type="button" class="sn-arrow next" aria-label="Show more menu items"><svg viewBox="0 0 24 24"><path d="M9 5l7 7-7 7" fill="none" stroke="currentColor" stroke-width="2.2"/></svg></button>
</nav>
%s<script>
(function(){
  var nav = document.querySelector('.secnav'), row = nav.querySelector('.sn-wrap');
  function update(){ var max = row.scrollWidth - row.clientWidth; nav.classList.toggle('can-prev', row.scrollLeft > 4); nav.classList.toggle('can-next', max > 4 && row.scrollLeft < max - 4); }
  nav.querySelector('.sn-arrow.next').addEventListener('click', function(){ row.scrollBy({ left: row.clientWidth * 0.6, behavior: 'smooth' }); });
  nav.querySelector('.sn-arrow.prev').addEventListener('click', function(){ row.scrollBy({ left: -row.clientWidth * 0.6, behavior: 'smooth' }); });
  row.addEventListener('scroll', update, { passive: true }); window.addEventListener('resize', update); update();
})();
</script>
<script>
/* Phone Menu button: opens the full list of sections; shows the current section beside it. */
(function(){
  var nav = document.querySelector('.secnav'), btn = nav && nav.querySelector('.sn-toggle'); if (!btn) return;
  var list = document.getElementById('sn-list'), cur = btn.querySelector('.sn-cur');
  function label(){ var a = list.querySelector('a[aria-current]'); cur.textContent = a ? a.textContent : ''; }
  function set(open){ nav.classList.toggle('open', open); btn.setAttribute('aria-expanded', open ? 'true' : 'false'); var w = btn.querySelector('.sn-word'); if (w) w.textContent = open ? 'Close' : 'Menu'; }
  btn.addEventListener('click', function(){ set(!nav.classList.contains('open')); });
  // Listen on window in the capture phase: the section-view script stops the click at document level, so nav never sees it.
  window.addEventListener('click', function(e){ if (e.target.closest && e.target.closest('#sn-list a')) set(false); }, true);
  window.addEventListener('popstate', function(){ set(false); });
  nav.addEventListener('keydown', function(e){ if (e.key === 'Escape' && nav.classList.contains('open')) { set(false); btn.focus(); } });
  document.addEventListener('click', function(e){ if (nav.classList.contains('open') && !nav.contains(e.target)) set(false); });
  if ('MutationObserver' in window) new MutationObserver(label).observe(list, { subtree: true, attributes: true, attributeFilter: ['aria-current'] });
  label();
})();
</script>
""" % (links, tabbar_html(current)))


def with_header(text, current, name):
    text = replace_region(text, HEAD_START, HEAD_END, header_html(current), name)
    return replace_region(text, CSS_START, CSS_END, HEADER_CSS, name)


def long_date(d):
    return "%d %s %d" % (d.day, d.strftime("%B"), d.year)


def short_date(d):
    return "%d %s %d" % (d.day, d.strftime("%b"), d.year)


def home_cards(arts):
    # Same stable numbering as the Insights page (oldest article = 01)
    order = {a["slug"]: i + 1 for i, a in enumerate(sorted(arts, key=lambda a: (a["_d"], a["slug"])))}
    out = []
    for a in arts[:HOME_CARDS]:
        img = ('<span class="art-img"><img src="%s" alt="" width="1200" height="627" loading="lazy"></span>' % e(a["image"])) if a.get("image") else ""
        out.append(
            '        <a class="art-card%s" href="/articles/%s/">%s<span class="art-no">Article %02d</span><span class="art-meta"><span class="art-topic">%s</span> &middot; %s &middot; %d min read</span>'
            '<span class="art-t">%s</span><span class="art-d">%s</span><span class="art-go">Read the article</span></a>'
            % (" has-img" if img else "", e(a["slug"]), img, order[a["slug"]], e(a["topic"]), short_date(a["_d"]), a["minutes"], e(a["title"]), e(a["summary"])))
    return "\n" + "\n".join(out) + "\n        "


def spotlight(arts):
    # First screen strip: the latest three articles, newest first, then an All Insights card; number and title only (swipe, no automatic movement)
    order = {a["slug"]: i + 1 for i, a in enumerate(sorted(arts, key=lambda a: (a["_d"], a["slug"])))}
    arrow = '<svg class="sp-arr" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M4 12h15M13 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>'
    lis = []
    for a in arts[:3]:  # latest three, then an end card to the full list (owner, 29 Nov 2026)
        ico = TOPIC_ICONS.get(a["topic"], "")
        ico = ('<span class="sp-ico" aria-hidden="true">%s</span>' % ico) if ico else ""
        lis.append('<li><a class="sp%s" href="/articles/%s/">%s<span class="sp-c"><span class="sp-k">Article %02d</span><span class="sp-t">%s</span></span>%s</a></li>'
                   % (" has-ico" if ico else "", e(a["slug"]), ico, order[a["slug"]], e(a["title"]), arrow))
    lis.append('<li><a class="sp sp-end" href="/insights/"><span class="sp-c"><span class="sp-k">All Insights</span><span class="sp-t">See all %d articles</span></span>%s</a></li>' % (len(arts), arrow))
    return ('\n        <div class="spot" aria-labelledby="spot-h"><div class="spot-top"><h2 id="spot-h" class="spot-h">Spotlight</h2><a class="spot-all" href="/insights/">See all insights</a></div>'
            '<div class="sp-wrap"><ul class="sp-row">' + "".join(lis) + '</ul>'
            '<button type="button" class="sp-nav prev" aria-label="Previous articles" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="2"/></svg></button>'
            '<button type="button" class="sp-nav next" aria-label="More articles" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7" fill="none" stroke="currentColor" stroke-width="2"/></svg></button>'
            '</div></div>\n        ')


def insights_page(arts):
    # Stable numbering: No. 1 is the first article ever published, so numbers never change as new ones arrive.
    order = {a["slug"]: i + 1 for i, a in enumerate(sorted(arts, key=lambda a: (a["_d"], a["slug"])))}
    items = []
    for a in arts:
        items.append(
            '        <li class="ins-item">\n'
            '          <div class="ins-body">\n'
            '            <p class="ins-no">Article %02d</p>\n'
            '            <p class="ins-meta"><span class="ins-topic">%s</span> &middot; <time datetime="%s">%s</time> &middot; <span class="nw">%d min read</span></p>\n'
            '            <h2 class="ins-t"><a href="/articles/%s/">%s</a></h2>\n'
            '            <p class="ins-d">%s</p>\n'
            '            <a class="ins-go" href="/articles/%s/" aria-label="Read the article: %s">Read the article</a>\n'
            '          </div>\n'
            '%s'
            '        </li>' % (order[a["slug"]], e(a["topic"]), a["date"], long_date(a["_d"]), a["minutes"], e(a["slug"]), e(a["title"]),
                              e(a["summary"]), e(a["slug"]), e(a["title"]),
                              ('          <a class="ins-img" href="/articles/%s/" tabindex="-1" aria-hidden="true"><img src="%s" alt="" width="1200" height="627" loading="lazy"></a>\n' % (e(a["slug"]), e(a["image"]))) if a.get("image") else ""))
    return with_header(PAGE.replace("<!--ITEMS-->", "\n".join(items)), "/insights/", "insights page")


def feed(arts):
    now = dt.datetime.now(dt.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    items = []
    for a in arts:
        pub = dt.datetime(a["_d"].year, a["_d"].month, a["_d"].day, 6, 0, tzinfo=dt.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
        url = "%s/articles/%s/" % (SITE, a["slug"])
        items.append(
            "    <item>\n      <title>%s</title>\n      <link>%s</link>\n      <guid isPermaLink=\"true\">%s</guid>\n"
            "      <pubDate>%s</pubDate>\n      <category>%s</category>\n      <description>%s</description>\n    </item>"
            % (e(a["title"]), url, url, pub, e(a["topic"]), e(a["summary"])))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n  <channel>\n'
            '    <title>The AI Treasurer: Insights</title>\n    <link>%s/insights/</link>\n'
            '    <atom:link href="%s/insights/feed.xml" rel="self" type="application/rss+xml"/>\n'
            '    <description>Practical views for CFOs and Treasurers, by Gopakumar Menon.</description>\n'
            '    <language>en-gb</language>\n    <lastBuildDate>%s</lastBuildDate>\n%s\n  </channel>\n</rss>\n'
            % (SITE, SITE, now, "\n".join(items)))


def sitemap_block(arts):
    newest = arts[0]["date"] if arts else dt.date.today().isoformat()
    rows = ["  <url>\n    <loc>%s/insights/</loc>\n    <lastmod>%s</lastmod>\n    <changefreq>weekly</changefreq>\n    <priority>0.8</priority>\n  </url>" % (SITE, newest)]
    for a in arts:
        rows.append("  <url>\n    <loc>%s/articles/%s/</loc>\n    <lastmod>%s</lastmod>\n    <changefreq>monthly</changefreq>\n    <priority>0.8</priority>\n  </url>" % (SITE, a["slug"], a["date"]))
    return "\n" + "\n".join(rows) + "\n  "


def replace_region(text, start, end, body, name):
    pat = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if len(pat.findall(text)) != 1:
        sys.exit("%s: expected exactly one %s ... %s region" % (name, start, end))
    return pat.sub(lambda m: start + body + end, text)


def write(path, text):
    full = os.path.join(HERE, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    old = open(full, encoding="utf-8").read() if os.path.exists(full) else None
    if old != text:
        open(full, "w", encoding="utf-8").write(text)
        print("updated", path)


def main():
    arts = load()
    check = "--check" in sys.argv
    outputs = {}
    for f in HOME_FILES:
        outputs[f] = replace_region(open(os.path.join(HERE, f), encoding="utf-8").read(), SPOT_START, SPOT_END, spotlight(arts), f)
    outputs["sitemap.xml"] = replace_region(open(os.path.join(HERE, "sitemap.xml"), encoding="utf-8").read(), MAP_START, MAP_END, sitemap_block(arts), "sitemap.xml")
    outputs["insights/index.html"] = insights_page(arts)
    for a in arts:
        ap = "articles/%s/index.html" % a["slug"]
        outputs[ap] = with_header(open(os.path.join(HERE, ap), encoding="utf-8").read(), "/insights/", ap)
    if check:
        print("insights check ok: %d article(s)" % len(arts))
        return
    outputs["insights/feed.xml"] = feed(arts)
    for path, text in outputs.items():
        write(path, text)


PAGE = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0D1A2C">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" sizes="32x32" href="/icon-32.png">
<link rel="apple-touch-icon" href="/icon-180.png">
<link rel="alternate" type="application/rss+xml" title="The AI Treasurer: Insights" href="/insights/feed.xml">
<title>Insights | The AI Treasurer</title>
<meta name="description" content="Practical views for CFOs and Treasurers on Treasury, Finance and AI, by Gopakumar Menon.">
<link rel="canonical" href="https://theaitreasurer.com/insights/">
<meta property="og:title" content="Insights | The AI Treasurer">
<meta property="og:description" content="Practical views for CFOs and Treasurers, by Gopakumar Menon.">
<meta property="og:type" content="website">
<meta property="og:url" content="https://theaitreasurer.com/insights/">
<meta property="og:image" content="https://theaitreasurer.com/img/ait-og-gopakumar.jpg?v=2">
<meta name="twitter:card" content="summary_large_image">
<!-- Generated by insights.py from data/insights.json. Do not edit by hand. -->
<style>
  :root { --navy: #14263F; --navy-deep: #0D1A2C; --on-dark: #DCE2EA; --on-dark-soft: #9FACBE; --gold-light: #E9CB85; --white: #FFFFFF;
    --serif: Charter, "Bitstream Charter", "Sitka Text", Cambria, Georgia, serif;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--navy-deep); color: var(--white); font-family: var(--sans); font-size: 18px; line-height: 1.6; -webkit-font-smoothing: antialiased; }
  a { color: var(--white); }
  a:focus-visible { outline: 3px solid var(--gold-light); outline-offset: 3px; }
  .wrap { max-width: 1240px; margin: 0 auto; padding: 0 20px; }
  /*SITE-HEADER-CSS-START*//*SITE-HEADER-CSS-END*/
  main { padding: 64px 0 72px; }
  h1 { font-family: var(--serif); font-size: clamp(34px, 4.4vw, 48px); line-height: 1.08; letter-spacing: -0.01em; margin: 0 0 10px; }
  .lede { margin: 0 0 34px; font-size: 18px; color: var(--on-dark); }
  .ins-list { list-style: none; margin: 0; padding: 0; }
  .ins-img { display: block; grid-column: 1; margin-top: 22px; border: 1px solid rgba(255,255,255,0.12); overflow: hidden; }
  .ins-img img { display: block; width: 100%; height: auto; transition: transform .4s ease; }
  .ins-img:hover img { transform: scale(1.02); }
  @media (min-width: 900px) {
    .ins-list .ins-item { grid-template-columns: minmax(0, 1fr) minmax(0, 480px); gap: 0 48px; padding-top: 28px; }
    .ins-img { grid-column: 2; grid-row: 1; margin-top: 4px; }
    .ins-body .ins-t { font-size: clamp(26px, 2.4vw, 32px); }
  }
  h1, h2 { text-wrap: balance; }
  .ins-item { display: grid; grid-template-columns: minmax(0, 1fr); gap: 0 8px; padding: 18px 0 0; margin: 0 0 40px; border-top: 3px solid #B08D3C; }
  .ins-no { margin: 0 0 8px; font-family: var(--sans); font-size: 12px; font-weight: 700; letter-spacing: 0.16em; text-transform: uppercase; color: var(--gold-light); }
  .lede + .ins-list { margin-top: 8px; }
  .ins-go { display: inline-block; margin-top: 14px; font-size: 15px; font-weight: 600; text-decoration: none; border-bottom: 1px solid var(--gold-light); padding-bottom: 2px; }
  .ins-go:hover { color: var(--gold-light); }
  .ins-meta { margin: 0 0 8px; font-size: 13px; letter-spacing: 0.04em; color: var(--on-dark-soft); }
  .ins-topic { color: var(--gold-light); font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; font-size: 12px; }
  .nw { white-space: nowrap; }
  .ins-t { font-family: var(--serif); font-size: clamp(22px, 2.6vw, 28px); line-height: 1.22; margin: 0 0 8px; }
  .ins-t a { text-decoration: none; }
  .ins-t a:hover { text-decoration: underline; text-decoration-color: var(--gold-light); text-underline-offset: 4px; }
  .ins-d { margin: 0; font-size: 17px; line-height: 1.55; color: var(--on-dark); max-width: 62ch; }
  .feed { margin: 28px 0 0; font-size: 14px; color: var(--on-dark-soft); }
  .feed a { color: var(--on-dark); }
  .next-band { background: #FFFFFF; border-top: 1px solid #CFCBC3; }
  .next-band a { display: flex; align-items: center; justify-content: space-between; gap: 24px; padding: 40px 0; text-decoration: none; color: #14263F; }
  .next-band .nb-copy { display: flex; flex-direction: column; gap: 6px; }
  .next-band .kicker { font-size: 12px; letter-spacing: 0.16em; text-transform: uppercase; font-weight: 700; color: #6E520F; }
  .next-band .nb-t { font-family: var(--serif); font-size: clamp(24px, 2.6vw, 32px); font-weight: 700; line-height: 1.15; }
  .next-band .nb-d { color: #3B4A60; font-size: 16px; }
  .next-band .nb-arrow { flex: none; width: 52px; height: 52px; border-radius: 50%; border: 1.5px solid #14263F; display: inline-flex; align-items: center; justify-content: center; transition: background 0.2s ease, color 0.2s ease; }
  .next-band a:hover .nb-arrow { background: #14263F; color: #FFFFFF; }
  .next-band a:hover .nb-t { text-decoration: underline; text-decoration-color: #B08D3C; text-underline-offset: 6px; }
  @media (max-width: 700px) { .next-band a { padding: 30px 0; } .next-band .nb-arrow { width: 44px; height: 44px; } }
  footer { border-top: 1px solid rgba(255,255,255,0.12); padding: 22px 0 40px; font-size: 13px; color: var(--on-dark-soft); }
  footer a { color: var(--on-dark); }
</style>
</head>
<body>
<!--SITE-HEADER-START--><!--SITE-HEADER-END-->
<main id="main">
  <div class="wrap">
    <h1>Insights</h1>
    <p class="lede">Practical views for CFOs and Treasurers, by Gopakumar Menon, CA, CPA, CTP.</p>
    <ol class="ins-list">
<!--ITEMS-->
    </ol>
  </div>
</main>
<aside class="next-band" aria-label="Next section">
  <div class="wrap"><a href="/#agentic"><span class="nb-copy"><span class="kicker">Next</span><span class="nb-t">Agentic Automation</span><span class="nb-d">Where AI agents fit in Treasury and Finance, and the control that keeps each one safe.</span></span><span class="nb-arrow" aria-hidden="true"><svg viewBox="0 0 24 24" width="20" height="20"><path d="M5 12h13M13 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="1.8"/></svg></span></a></div>
</aside>
<footer>
  <div class="wrap"><p><a href="/#about">About the author</a> &middot; &copy; The AI Treasurer &middot; Views are personal and not financial or professional advice &middot; <a href="/">theaitreasurer.com</a></p></div>
</footer>
<script src="/rating.js" defer></script>
</body>
</html>
'''

if __name__ == "__main__":
    main()
