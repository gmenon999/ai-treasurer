// Markets tab news ticker (owner, 14 Dec 2026).
// Reads a fixed list of public RSS feeds, keeps Treasury-relevant headlines, and returns
// headline + outlet + link only (never article text). No AI model is called.
// Netlify's CDN caches the response for 15 minutes, so the feeds are read a few times an
// hour however many people open the page, and nothing is committed or redeployed.
// Guardrail: any headline that mentions Qatar, QatarEnergy, Woqod, QCB or Doha is dropped
// (site rule: nothing negative about them; a keyword filter cannot judge tone, so none run).

type Feed = { name: string; url: string; kind: "cb" | "wire"; maxAgeH: number };

const FEEDS: Feed[] = [
  { name: "Federal Reserve", url: "https://www.federalreserve.gov/feeds/press_all.xml", kind: "cb", maxAgeH: 168 },
  { name: "ECB", url: "https://www.ecb.europa.eu/rss/press.html", kind: "cb", maxAgeH: 168 },
  { name: "Bank of England", url: "https://www.bankofengland.co.uk/rss/news", kind: "cb", maxAgeH: 168 },
  { name: "RBI", url: "https://www.rbi.org.in/pressreleases_rss.xml", kind: "cb", maxAgeH: 96 },
  { name: "BIS", url: "https://www.bis.org/doclist/all_pressrels.rss", kind: "cb", maxAgeH: 336 },
  { name: "CNBC", url: "https://www.cnbc.com/id/10000664/device/rss/rss.html", kind: "wire", maxAgeH: 48 },
  { name: "CNBC", url: "https://www.cnbc.com/id/20910258/device/rss/rss.html", kind: "wire", maxAgeH: 48 },
  { name: "MarketWatch", url: "https://feeds.content.dowjones.io/public/rss/mw_marketpulse", kind: "wire", maxAgeH: 48 },
  { name: "MarketWatch", url: "https://feeds.content.dowjones.io/public/rss/mw_topstories", kind: "wire", maxAgeH: 48 },
];

const GUARD = /\b(qatar\w*|doha|woqod|qcb)\b/i;
const BLOCK = /\b(killed|kills|dies|died|dead|death|murder\w*|shooting|stabbing|rape|abuse|suicide|celebrity|divorce|wedding|my (wife|husband|son|daughter|mother|father|parents)|should i|how do i|can i|am i|i'm|i am|i have|i work|retire\w*|horoscope|recipe|former employees?|enforcement actions?|personnel|appoint\w*|vacanc\w*|recruit\w*|tender|holiday|webinar|speech by|interview with)\b/i;
const TOPIC = /\b(fed|federal reserve|fomc|ecb|central banks?|bank of england|boe|boj|pboc|rbi|rates?|yields?|bonds?|gilts?|bunds?|treasur\w*|dollar|euro|yen|yuan|rupee|sterling|currenc\w*|fx|forex|inflation|cpi|ppi|liquidity|credit|debt|oil|brent|crude|opec\+?|gold|stocks?|equit\w*|markets?|s&p|nasdaq|dow|payments?|stablecoins?|tokeni[sz]\w*|crypto|bitcoin|ai|artificial intelligence|tariffs?|trade|gdp|econom\w*|recession|jobs report|payrolls|banks?|banking|imf|bis|basel|regulat\w*|sanctions?)\b/i;

const MAX_ITEMS = 18;
const PER_SOURCE = 4;

function decode(s: string): string {
  return s
    .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1")
    .replace(/<[^>]+>/g, "")
    .replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(+n))
    .replace(/&#x([0-9a-f]+);/gi, (_, n) => String.fromCodePoint(parseInt(n, 16)))
    .replace(/&quot;/g, '"').replace(/&apos;|&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">")
    .replace(/&nbsp;/g, " ").replace(/&amp;/g, "&")
    .replace(/\s+/g, " ")
    .trim();
}

function tag(block: string, names: string[]): string {
  for (const n of names) {
    const m = block.match(new RegExp(`<${n}(?:\\s[^>]*)?>([\\s\\S]*?)</${n}>`, "i"));
    if (m && m[1].trim()) return decode(m[1]);
  }
  return "";
}

function link(block: string): string {
  const href = block.match(/<link\b[^>]*\bhref="([^"]+)"/i);
  const raw = href ? href[1] : tag(block, ["link", "guid"]);
  const url = decode(raw).replace(/&amp;/g, "&");
  return /^https?:\/\//i.test(url) ? url : "";
}

type Item = { t: string; s: string; u: string; d: string };

function parse(xml: string, feed: Feed, now: number): Item[] {
  const blocks = xml.match(/<(item|entry)\b[\s\S]*?<\/\1>/gi) || [];
  const out: Item[] = [];
  for (const b of blocks) {
    const t = tag(b, ["title"]);
    const u = link(b);
    const ds = tag(b, ["pubDate", "dc:date", "published", "updated"]);
    const when = Date.parse(ds);
    if (!t || !u || isNaN(when)) continue;
    if (when > now + 3600e3 || now - when > feed.maxAgeH * 3600e3) continue;
    if (GUARD.test(t) || GUARD.test(u)) continue;
    if (BLOCK.test(t)) continue;
    if (feed.kind === "wire" && !TOPIC.test(t)) continue;
    if (t.length < 20 || t.length > 180) continue;
    out.push({ t, s: feed.name, u, d: new Date(when).toISOString() });
  }
  return out;
}

async function read(feed: Feed, now: number): Promise<{ ok: boolean; items: Item[] }> {
  try {
    const r = await fetch(feed.url, {
      headers: {
        "User-Agent": "Mozilla/5.0 (compatible; TheAITreasurerNews/1.0; +https://theaitreasurer.com)",
        Accept: "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5",
      },
      signal: AbortSignal.timeout(6000),
    });
    if (!r.ok) return { ok: false, items: [] };
    return { ok: true, items: parse(await r.text(), feed, now) };
  } catch {
    return { ok: false, items: [] };
  }
}

export default async (req: Request) => {
  const now = Date.now();
  const results = await Promise.all(FEEDS.map((f) => read(f, now)));

  const seen = new Set<string>();
  const perSource: Record<string, number> = {};
  const items = results
    .flatMap((r) => r.items)
    .sort((a, b) => b.d.localeCompare(a.d))
    .filter((it) => {
      const key = it.t.toLowerCase().replace(/[^a-z0-9]+/g, "").slice(0, 80);
      if (seen.has(key)) return false;
      seen.add(key);
      perSource[it.s] = (perSource[it.s] || 0) + 1;
      return perSource[it.s] <= PER_SOURCE;
    })
    .slice(0, MAX_ITEMS);

  const body: Record<string, unknown> = { updated: new Date(now).toISOString(), items };
  if (new URL(req.url).searchParams.has("debug")) {
    body.feeds = FEEDS.map((f, i) => ({ name: f.name, url: f.url, ok: results[i].ok, kept: results[i].items.length }));
  }

  const ttl = items.length ? 900 : 120;
  return new Response(JSON.stringify(body), {
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "public, max-age=300",
      "Netlify-CDN-Cache-Control": `public, durable, s-maxage=${ttl}, stale-while-revalidate=1800`,
      "Netlify-Vary": "query=debug",
    },
  });
};

export const config = { path: "/api/news" };
