"""StockLens NAV-gap core, reused logic from existing StockLens pipeline.

Starting point declaration: StockLens (Coinbase Tokenised Stocks NAV +
DexScreener DEX prices on Base, gap=(DEX-NAV)/NAV, stale-NAV flags,
liquidity/volume floors) pre-exists this hackathon. New for Merry Shipmas:
this Python agent wrapper, intent parsing, ACP chat interface.
"""
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

COINBASE_URL = "https://api.coinbase.com/v1/tokenized-stocks?page_size=500"
DEX_URL = "https://api.dexscreener.com/latest/dex/tokens/{address}"
LIQ_FLOOR, VOL_FLOOR = 50_000, 25_000  # StockLens floors (13 Dec threat model)
SAMPLE_PATH = Path(__file__).resolve().parent.parent / "data" / "sample-nav-gaps.json"

# Same ten headline tokens as the live StockLens site. Addresses are public
# contract identifiers, not credentials.
HEADLINE = [
    ("AAPLc", "0xb200000000000000000000C2e324d24d7eEcd1fb"),
    ("AMZNc", "0xb200000000000000000000d9192b6B456483C2E8"),
    ("GOOGLc", "0xb2000000000000000000002D0BA3164cc74f58B7"),
    ("METAc", "0xb2000000000000000000008bC8786B856E61707C"),
    ("MSFTc", "0xB200000000000000000000Ab99cFa739E253872B"),
    ("MSTRc", "0xb2000000000000000000004884b426556b92883d"),
    ("NVDAc", "0xb20000000000000000000078ee7ce2fE4908108C"),
    ("SNDKc", "0xb200000000000000000000397293Cb8cda9a10c5"),
    ("SPCXc", "0xb2000000000000000000007b9fcbd005511aCBd5"),
    ("TSLAc", "0xb2000000000000000000001e800a7f5189430cD0"),
]


def _float(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def gap_pct(dex, nav):
    dex, nav = _float(dex), _float(nav)
    return (dex - nav) / nav * 100 if dex is not None and nav else None


def is_stale(nav_updated_at, now=None):
    """Match StockLens: NAV is stale after 30h, or carried over a weekend."""
    if not nav_updated_at:
        return True
    now = now or datetime.now(timezone.utc)
    try:
        ts = datetime.fromisoformat(str(nav_updated_at).replace("Z", "+00:00"))
    except ValueError:
        return True
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    if now.weekday() >= 5 and ts.date() != now.date():
        return True
    return (now - ts).total_seconds() > 30 * 3600


def analyse(rows, now=None):
    out = []
    for r in rows:
        g = gap_pct(r.get("dex_price_usd"), r.get("nav_price_usd"))
        if g is None:
            g = _float(r.get("nav_gap_pct"))
        liquidity = _float(r.get("liquidity_usd"))
        volume = _float(r.get("volume_24h_usd"))
        thin = (
            liquidity is None
            or volume is None
            or liquidity < LIQ_FLOOR
            or volume < VOL_FLOOR
        )
        out.append(
            {
                **r,
                "gap_pct": round(g, 3) if g is not None else None,
                "stale_nav": is_stale(r.get("nav_price_updated_at"), now),
                "thin_market": thin,
            }
        )
    return sorted(out, key=lambda x: abs(x["gap_pct"] or 0), reverse=True)


def _get_json(url, timeout=20):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "stocklens-nav-gap-agent", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _fetch_coinbase_tokens():
    # Coinbase paginates by cursor, not page number: follow
    # next_page_token -> page_token until omitted (fixed 15 Dec 2026;
    # the old ?page=N loop never advanced past the first 500 tokens
    # and would not terminate once the list passed 500).
    tokens, seen, page_token = [], set(), None
    for _ in range(20):
        url = COINBASE_URL
        if page_token:
            url += "&page_token=" + urllib.parse.quote(page_token, safe="")
        data = _get_json(url)
        tokens.extend(data.get("tokens") or data.get("data") or [])
        page_token = data.get("next_page_token")
        if not page_token or page_token in seen:
            return tokens
        seen.add(page_token)
    return tokens


def best_base_pair(pairs, address):
    """Highest-liquidity Base pair whose base token is the requested token."""
    candidates = [
        p
        for p in (pairs or [])
        if p.get("chainId") == "base"
        and (p.get("baseToken") or {}).get("address", "").lower() == address.lower()
        and _float(p.get("priceUsd")) is not None
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda p: _float((p.get("liquidity") or {}).get("usd")) or 0)


def rows_from_live_payloads(tokens, dex_payloads):
    """Join Coinbase NAVs to DexScreener pairs; pure helper for tests."""
    by_address = {
        str(t.get("contract_address", "")).lower(): t
        for t in tokens
        if t.get("contract_address")
    }
    rows = []
    for symbol, address in HEADLINE:
        token = by_address.get(address.lower())
        pair = best_base_pair((dex_payloads.get(address) or {}).get("pairs"), address)
        if not token or not pair or _float(token.get("nav_price")) is None:
            continue
        rows.append(
            {
                "symbol": token.get("symbol") or symbol,
                "address": address,
                "name": token.get("name") or symbol,
                "dex_price_usd": _float(pair.get("priceUsd")),
                "dex_pair_url": pair.get("url"),
                "liquidity_usd": _float((pair.get("liquidity") or {}).get("usd")),
                "volume_24h_usd": _float((pair.get("volume") or {}).get("h24")),
                "price_change_24h_pct": _float((pair.get("priceChange") or {}).get("h24")),
                "nav_price_usd": _float(token.get("nav_price")),
                "nav_price_updated_at": token.get("nav_price_updated_at"),
                "multiplier": token.get("multiplier"),
            }
        )
    if not rows:
        raise ValueError("no headline tokens had both a live NAV and a Base DEX pair")
    return rows


def fetch_live():
    """Fetch current Coinbase NAVs and DexScreener Base prices.

    This runs server-side in the agent, so Coinbase's lack of browser CORS
    headers does not apply. DexScreener is queried per token because its
    batch response can cap pairs and silently drop headline tokens.
    """
    tokens = _fetch_coinbase_tokens()

    def fetch_dex(item):
        symbol, address = item
        try:
            return address, _get_json(DEX_URL.format(address=address))
        except Exception:
            return address, {"pairs": []}

    with ThreadPoolExecutor(max_workers=5) as pool:
        dex_payloads = dict(pool.map(fetch_dex, HEADLINE))
    return rows_from_live_payloads(tokens, dex_payloads)


def load_sample(path=None):
    with open(path or SAMPLE_PATH) as f:
        return json.load(f)["rows"]


def _requested_row(query, rows):
    words = set(re.findall(r"[a-z0-9]+", query.lower()))
    for r in rows:
        symbol = r["symbol"].lower()
        underlying = symbol[:-1] if symbol.endswith("c") else symbol
        if symbol in words or underlying in words:
            return r
    return None


def _gap_word(gap):
    """Plain-words label so a signed percentage needs no decoding."""
    if gap is None or abs(gap) < 0.005:
        return "in line with NAV"
    return f"{abs(gap):.3f}% {'premium to' if gap > 0 else 'discount to'} NAV"


def answer(query, rows=None):
    """Answer from live data by default; sample data is labelled if used."""
    source_note = ""
    if rows is None:
        try:
            rows = fetch_live()
            checked = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")
            source_note = f"Live Coinbase NAV + DexScreener Base prices, checked {checked}. "
        except Exception:
            rows = load_sample()
            source_note = (
                "Live data unavailable, so this uses the labelled 13 Dec 2026 "
                "sample snapshot. "
            )

    analysed = analyse(rows)
    r = _requested_row(query, analysed)
    if r:
        return (
            f"{source_note}{r['symbol']} ({r['name']}): DEX ${r['dex_price_usd']:,.2f} "
            f"vs NAV ${r['nav_price_usd']:,.2f} = gap {r['gap_pct']:+.3f}% "
            f"({_gap_word(r['gap_pct'])}). "
            "NAV is the underlying stock's reference value; DEX is the "
            "on-chain trading price. "
            f"{'⚠ NAV stale (weekend/prior close). ' if r['stale_nav'] else ''}"
            f"{'⚠ Thin market — treat gap with caution. ' if r['thin_market'] else ''}"
            f"Liquidity ${r['liquidity_usd']:,.0f}, 24h vol ${r['volume_24h_usd']:,.0f}. "
            f"{'NAV updated ' + str(r['nav_price_updated_at']) + '. ' if r.get('nav_price_updated_at') else ''}"
            "Not financial advice."
        )

    top = [r for r in analysed if not r["thin_market"]][:5]
    lines = [
        f"{i}. {r['symbol']}: {r['gap_pct']:+.3f}% ({_gap_word(r['gap_pct'])})"
        f"{' (stale NAV)' if r['stale_nav'] else ''}"
        for i, r in enumerate(top, 1)
    ]
    return (
        f"{source_note}Widest tokenised-stock NAV gaps "
        "(liquid only = liquidity $50K+ and 24h volume $25K+, widest first):\n"
        + "\n".join(lines)
        + "\nNAV is the underlying stock's reference value; a premium means "
        "the on-chain price is above it, a discount below it."
        "\nAsk about a ticker, e.g. 'AAPL gap?', 'TSLA gap?' or "
        "'NVDA gap?' Not financial advice."
    )


if __name__ == "__main__":
    import sys

    print(answer(" ".join(sys.argv[1:]) or "widest gaps"))
