# steady-tide-equities-nabilavip

[![make.fun · predicted-stocks-race-01](https://make.fun/badge/predicted-stocks-race-01.svg)](https://make.fun/bounty/predicted-stocks-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-race-01)
[![rank](https://make.fun/badge/predicted-stocks-race-01/alfarelbimaa/steady-tide-equities-nabilavip/rank.svg)](https://make.fun/bounty/predicted-stocks-race-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-race-01)
[![reward](https://make.fun/badge/predicted-stocks-race-01/alfarelbimaa/steady-tide-equities-nabilavip/reward.svg)](https://make.fun/bounty/predicted-stocks-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-race-01)

**Steady Tide Equities** — Conservative MPPM(gamma=10) US equities paper-trading bot for predicted.gg: a single-digit-percent diversified long book (SPY/AAPL/MSFT) entered in time-spaced tranches during NYSE hours with a momentum deferral filter, take-profit trims, a hard drawdown budget that halves the book, and a flatten into the deadline. Equities fills only; the bind order rests far below touch on BTC-USD and never fills. No leverage, no lottery sizing.

## Strategy

- Target exposure 9% of equity: SPY 4.5%, AAPL 2.7%, MSFT 1.8%.
- Six tranches per symbol, 20 minutes apart, each split into <=$250 chunks under the venue volume cap (36+ fills by construction), every order tagged `mf1.<commit8>.<n>`.
- Tranche deferred while 25-minute momentum is below -0.4%; forced from 6h before the deadline so the 10-fill gate is never missed.
- Take-profit trim above 1.4x target weight; book halved once on a -1.2% equity drawdown from peak; flattened 45 minutes before the deadline.
- `PREDICTED.json` binds the fresh predicted.gg agent to this make.fun entry by signed receipt; the sandbox entrypoint `main.py` only copies it to the output directory. No secrets in the repo: the live bot reads `CT_API_KEY` and `RACE_COMMIT8` from its environment.

## Run the live bot

```sh
CT_API_KEY=... RACE_COMMIT8=<commit8> STEADY_TIDE_CONFIG="$(cat config.json)" python3 python/main.py
```
