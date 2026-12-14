# StockLens NAV-Gap Agent — Merry Shipmas (Fetch.ai track)

![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)

An ASI:One-discoverable agent you can hire to check tokenised-stock pricing:
it compares live DEX prices on Base against Coinbase Tokenised Stocks NAV,
computes `gap = (DEX − NAV) / NAV`, and flags stale NAVs (24/5 feeds,
weekend gaps are partly staleness artefacts) and thin markets
(liquidity < $50K or 24h volume < $25K excluded from headline gaps).
Ask in ASI:One: "widest NAV gaps?" or "AAPL gap?" — workflow completes
inside the ASI:One conversation, no custom frontend. Not financial advice.

- **Agentverse (hosted):** [@stocklens-nav-gap](https://agentverse.ai/agents/details/agent1qfe5su40w5qgt44yxvg5z85tmtv8ucrwfcersycxsdplzk3cpehccctwg65/profile)
  — agent address `agent1qfe5su40w5qgt44yxvg5z85tmtv8ucrwfcersycxsdplzk3cpehccctwg65`
- **ASI:One:** @stocklens-agent
- **Hosted code:** `hosted_agent.py` is the single-file version pasted into
  the Agentverse hosted agent (no seed/env/local files; Agentverse provides
  identity and hosting). `agent/agent.py` + `agent/stocklens_core.py` are the
  local mailbox-mode version of the same logic.

## Starting point (honest declaration)
StockLens pre-exists this hackathon: live site stocklens-base.netlify.app,
daily briefings, Coinbase + Chainlink NAV + DexScreener pipeline
(`~/workspace/stocklens-v2/`). **New for Merry Shipmas:** this Python agent
wrapper, intent handling, Agent Chat Protocol interface, Agentverse
registration and ASI:One discoverability. Progress scoring (40 pts) should
judge that delta.

## Run / test
```sh
python3 tests/test_core.py            # offline; sample + live-payload join tests
python3 agent/stocklens_core.py "widest gaps"  # live Coinbase NAV + DexScreener
pip install "uagents==0.25.5" python-dotenv
cp .env.example .env                  # fill via secure flow, never commit
python3 agent/agent.py                # port 8001, mailbox mode
```
The agent fetches live data for every answer. If both live sources fail, it
falls back to the 13 Dec 2026 sample and says so in the reply. Then create
the mailbox via the Agent Inspector link in startup logs, register on
Agentverse with name/keywords, test through ASI:One.

## Requirements mapping (Fetch.ai hackpack)
Agentverse registration ✅ hosted @stocklens-nav-gap |
ACP (chat protocol 0.3.0) ✅ code |
ASI:One @stocklens-agent ✅ | real problem ✅ |
tool execution ✅ live data + gap analysis | primary workflow in ASI:One ✅ |
public GitHub repo ✅ this repo.
