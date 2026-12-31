"""One model, one call. The draft arrives encrypted and the answer leaves encrypted (public log)."""
import os, subprocess, sys, time, requests
H = {"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"].strip(), "X-Title": "The AI Treasurer second council"}
B = "https://openrouter.ai/api/v1/"
MODEL, LIMIT_USD, KEEP_USD = "openai/gpt-6.3-astra", 0.50, 5.00
k = requests.get(B + "key", headers=H, timeout=20).json().get("data") or {}
c = requests.get(B + "credits", headers=H, timeout=20).json().get("data") or {}
cap = k.get("limit_remaining")
bal = c["total_credits"] - c["total_usage"] if c.get("total_credits") is not None else None
if bal is None or bal < KEEP_USD or (cap is not None and cap < KEEP_USD):
    sys.exit("Stopped before spending: not enough headroom, or balance unreadable.")
pr = next((m["pricing"] for m in requests.get(B + "models", timeout=30).json()["data"] if m["id"] == MODEL), None)
if not pr:
    sys.exit("Stopped before spending: model or price not found.")
pin, pout = float(pr["prompt"]), float(pr["completion"])
# worst case: draft about 2k tokens plus at most 12k characters of search text, resent over 3 steps: under 16k; $0.08 search fees
room = LIMIT_USD - 0.08 - 16000 * pin
max_out = min(6000, int(room / pout)) if pout else 9000
print(f"price in={pin*1e6:.2f} out={pout*1e6:.2f} per million; max_tokens={max_out}")
if max_out < 3000:
    sys.exit("Stopped before spending: the limit is too low for a useful answer.")
blob = None
for _ in range(60):
    subprocess.run(["git", "fetch", "-q", "origin", "second-council"], check=False)
    r = subprocess.run(["git", "show", "FETCH_HEAD:second_council/draft.cms"], capture_output=True)
    if r.returncode == 0:
        d = subprocess.run(["openssl", "cms", "-decrypt", "-inform", "PEM", "-inkey", "/tmp/run.key"], input=r.stdout, capture_output=True)
        if d.returncode == 0 and d.stdout:
            blob = d.stdout.decode(); break
    time.sleep(8)
if not blob:
    sys.exit("Stopped before spending: no readable draft arrived.")
body = {"model": MODEL, "messages": [{"role": "user", "content": blob}], "max_tokens": max_out,
        "reasoning": {"effort": "low"}, "usage": {"include": True}, "max_tool_calls": 2,
        "tools": [{"type": "openrouter:web_search", "parameters": {"max_uses": 2, "max_results": 4, "max_characters": 1500}}]}
r = requests.post(B + "chat/completions", headers=H, json=body, timeout=400)
d = r.json()
if r.status_code != 200 or "choices" not in d:
    sys.exit(f"failed {r.status_code}")
u = d.get("usage") or {}
print(f"served={d.get('model')} in={u.get('prompt_tokens')} out={u.get('completion_tokens')} usd={float(u.get('cost') or 0):.4f} finish={d['choices'][0].get('finish_reason')}")
print(subprocess.run(["openssl", "cms", "-encrypt", "-aes256", "-outform", "PEM", "second_council/cert.pem"],
      input=(d["choices"][0]["message"].get("content") or "(empty)").encode(), capture_output=True, check=True).stdout.decode())
