import json, os, urllib.request, urllib.error
def f(p): return open(p, encoding="utf-8").read()
parts = [f("audit/brief.txt")]
for p in ("generate.py", "story_dates.py", "check_stale.py", ".github/workflows/daily.yml", "audit/logs.txt", "audit/docs.txt"):
    parts.append("\n\n##### FILE: %s\n%s" % (p, f(p)))
body = {"model": "openai/gpt-6.3-astra", "messages": [{"role": "user", "content": "".join(parts)}],
        "max_tokens": 24000, "reasoning": {"effort": "medium"}, "usage": {"include": True}}
req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
      {"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"].strip(), "Content-Type": "application/json", "X-Title": "The AI Treasurer audit"})
try:
    d = json.load(urllib.request.urlopen(req, timeout=1100))
except urllib.error.HTTPError as e:
    print("HTTP", e.code, e.read()[:800].decode("utf-8", "replace")); raise SystemExit(1)
print("MODEL", d.get("model"), "USAGE", json.dumps(d.get("usage"))[:500], "FINISH", (d.get("choices") or [{}])[0].get("finish_reason"))
print("AUDIT-START"); print((d.get("choices") or [{}])[0].get("message", {}).get("content")); print("AUDIT-END")
