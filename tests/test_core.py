import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
from stocklens_core import (
    HEADLINE,
    analyse,
    answer,
    best_base_pair,
    gap_pct,
    is_stale,
    load_sample,
    rows_from_live_payloads,
)

assert abs(gap_pct(101, 100) - 1.0) < 1e-9
sample = load_sample()
rows = analyse(sample)
assert rows and all("stale_nav" in r and "thin_market" in r for r in rows)
assert "gap" in answer("AAPL gap?", rows=sample).lower()
assert "Widest" in answer("widest gaps", rows=sample)

# Staleness matches the live StockLens site: 30h, plus weekend carry-over.
monday = datetime(2026, 12, 14, 11, 0, tzinfo=timezone.utc)
assert not is_stale("2026-12-14T10:00:00Z", monday)
assert is_stale("2026-12-12T00:00:00Z", monday)
sunday = datetime(2026, 12, 13, 11, 0, tzinfo=timezone.utc)
assert is_stale("2026-12-12T23:00:00Z", sunday)

# Live join: choose the deepest Base pair for the exact token, ignore others.
symbol, address = HEADLINE[0]
pair = best_base_pair(
    [
        {"chainId": "base", "baseToken": {"address": address}, "priceUsd": "100", "liquidity": {"usd": 10}},
        {"chainId": "base", "baseToken": {"address": address}, "priceUsd": "101", "liquidity": {"usd": 20}},
        {"chainId": "ethereum", "baseToken": {"address": address}, "priceUsd": "999", "liquidity": {"usd": 999}},
    ],
    address,
)
assert pair["priceUsd"] == "101"

live_rows = rows_from_live_payloads(
    [
        {
            "contract_address": address,
            "symbol": symbol,
            "name": "Apple Inc.",
            "nav_price": 100,
            "nav_price_updated_at": "2026-12-14T10:00:00Z",
        }
    ],
    {
        address: {
            "pairs": [
                {
                    "chainId": "base",
                    "baseToken": {"address": address},
                    "priceUsd": "101",
                    "liquidity": {"usd": 100000},
                    "volume": {"h24": 50000},
                    "priceChange": {"h24": 1.2},
                    "url": "https://example.invalid/pair",
                }
            ]
        }
    },
)
assert len(live_rows) == 1
assert analyse(live_rows, now=monday)[0]["gap_pct"] == 1.0
assert "+1.000%" in answer("AAPL gap?", rows=live_rows)

print(f"PASS {len(rows)} sample rows, widest {rows[0]['symbol']} {rows[0]['gap_pct']:+.3f}%; live join OK")
