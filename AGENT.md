# AGENT.md — predicted-stocks-race-01

Entry for `predicted-stocks-race-01` (predicted.gg paper trading, MPPM gamma=10). Sandbox `main.py` copies `PREDICTED.json` to output; live bot is `python/main.py` (stdlib only, env keys, orders tagged mf1.<commit8>.<n>); bind via `python/bind.py`. Conservative sizing by design: single-digit-percent exposure, tranche entries, drawdown budget, deadline flatten.
