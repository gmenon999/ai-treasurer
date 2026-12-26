"""Second council: one short review per model. Answers are encrypted before they reach the public log."""
import os, subprocess, sys, requests
H = {"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"].strip(), "X-Title": "The AI Treasurer second council"}
B = "https://openrouter.ai/api/v1/"
MODELS = ["anthropic/claude-fable-5.2", "openai/gpt-6.3-astra", "meta/muse-spark-1.3"]
STOP_USD, KEEP_USD = 1.00, 5.00  # stop after this spend; leave at least this for the daily briefing
k = requests.get(B + "key", headers=H, timeout=20).json().get("data") or {}
c = requests.get(B + "credits", headers=H, timeout=20).json().get("data") or {}
cap = k.get("limit_remaining")
bal = c["total_credits"] - c["total_usage"] if c.get("total_credits") is not None else None
if bal is None or bal < KEEP_USD or (cap is not None and cap < KEEP_USD):
    sys.exit("Stopped before spending: not enough headroom, or balance unreadable.")
prompt = open("second_council/prompt.txt").read()
out, spent = [], 0.0
for m in MODELS:
    if spent >= STOP_USD:
        print("skipped (spend stop):", m); continue
    body = {"model": m, "messages": [{"role": "user", "content": prompt}], "max_tokens": 5000,
            "reasoning": {"effort": "low"}, "usage": {"include": True}, "max_tool_calls": 2,
            "tools": [{"type": "openrouter:web_search", "parameters": {"max_uses": 2, "max_results": 4, "max_characters": 1500}}]}
    try:
        r = requests.post(B + "chat/completions", headers=H, json=body, timeout=300)
        d = r.json()
        if r.status_code != 200 or "choices" not in d:
            print(m, "failed", r.status_code, str(d.get("error"))[:300]); continue
        u = d.get("usage") or {}; cost = float(u.get("cost") or 0); spent += cost
        print(f"{m} served={d.get('model')} in={u.get('prompt_tokens')} out={u.get('completion_tokens')} usd={cost:.4f} finish={d['choices'][0].get('finish_reason')}")
        out.append(f"##### {m}\n{d['choices'][0]['message'].get('content') or '(empty)'}\n")
    except Exception as e:
        print(m, "error", type(e).__name__)
print(f"TOTAL usd={spent:.4f}")
if out:
    print(subprocess.run(["openssl", "cms", "-encrypt", "-aes256", "-outform", "PEM", "second_council/cert.pem"],
          input="\n".join(out).encode(), capture_output=True, check=True).stdout.decode())
