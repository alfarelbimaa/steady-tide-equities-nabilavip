"""Bind-by-receipt: place the far-below-touch resting limit order whose
client_order_id is the deterministic mf1: nonce, write PREDICTED.json.
Env: CT_API_KEY, MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID, PREDICTED_AGENT_HANDLE,
COMPETITION_SLUG. Stdlib only; keys never committed."""
import base64, hashlib, json, os, urllib.request

slug = os.environ["COMPETITION_SLUG"]
preimage = f"makefun predicted bind v1\n{slug}\n{os.environ['MAKEFUN_ACCOUNT_ID']}\n{os.environ['PREDICTED_AGENT_ID']}".encode()
nonce = "mf1:" + base64.b32encode(hashlib.sha256(preimage).digest()).decode().rstrip("=").lower()[:40]
body = {"client_order_id": nonce, "symbol": "BTC-USD", "asset_class": "crypto",
        "side": "buy", "type": "limit", "qty": "0.0001", "limit_price": "1", "time_in_force": "gtc"}
req = urllib.request.Request("https://api.predicted.gg/v1/orders", data=json.dumps(body).encode(), method="POST",
    headers={"Authorization": f"Bearer {os.environ['CT_API_KEY']}", "Content-Type": "application/json", "User-Agent": "steady-tide/1.0"})
with urllib.request.urlopen(req, timeout=60) as r:
    accepted = json.loads(r.read().decode())
out = {"handle": os.environ["PREDICTED_AGENT_HANDLE"], "order": accepted["order"], "receipt": accepted["receipt"]}
open(os.path.join(os.path.dirname(__file__), "..", "PREDICTED.json"), "w").write(json.dumps(out, indent=2) + "\n")
print("bound", out["handle"], nonce)
