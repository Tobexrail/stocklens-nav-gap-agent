"""StockLens NAV-gap agent — single-file Agentverse HOSTED version.

Paste into an Agentverse hosted agent using the Chat Protocol template.
No seed/env/dotenv/local files: Agentverse provides identity/hosting.
Live Coinbase Tokenised Stocks NAV + DexScreener Base DEX prices,
gap=(DEX-NAV)/NAV, stale-NAV flags, $50K liquidity / $25K volume floors.
If live sources fail, falls back to the labelled 13 Dec 2026 sample
inlined below. Not financial advice.

Starting point declaration: StockLens (live site + pipeline) pre-exists
Merry Shipmas; new for Shipmas is this agent wrapper, intent parsing,
Agent Chat Protocol interface and Agentverse/ASI:One discoverability.
"""
import asyncio
import json
import re
import requests
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

# Labelled fallback only (13 Dec 2026 snapshot; NAVs were Friday-close).
SAMPLE_ROWS = [{'symbol': 'AAPLc',
  'address': '0xb200000000000000000000C2e324d24d7eEcd1fb',
  'name': 'Apple Inc.',
  'dex_price_usd': 340.71,
  'liquidity_usd': 417383.36,
  'volume_24h_usd': 2276113.49,
  'nav_price_usd': 339.64321883,
  'nav_price_updated_at': '2026-12-11T20:11:08Z',
  'nav_gap_pct': 0.314},
 {'symbol': 'AMZNc',
  'address': '0xb200000000000000000000d9192b6B456483C2E8',
  'name': 'Amazon.com Inc.',
  'dex_price_usd': 253.68,
  'liquidity_usd': 28279.9,
  'volume_24h_usd': 458.6,
  'nav_price_usd': 253.01999999,
  'nav_price_updated_at': '2026-12-11T17:26:14Z',
  'nav_gap_pct': 0.261},
 {'symbol': 'GOOGLc',
  'address': '0xb2000000000000000000002D0BA3164cc74f58B7',
  'name': 'Alphabet Inc.',
  'dex_price_usd': 271.49,
  'liquidity_usd': 1832454.58,
  'volume_24h_usd': 5437508.3,
  'nav_price_usd': 269.58662782,
  'nav_price_updated_at': '2026-12-11T21:03:22Z',
  'nav_gap_pct': 0.706},
 {'symbol': 'METAc',
  'address': '0xb2000000000000000000008bC8786B856E61707C',
  'name': 'Meta Platforms Inc.',
  'dex_price_usd': 691.89,
  'liquidity_usd': 1246518.66,
  'volume_24h_usd': 4748746.8,
  'nav_price_usd': 688.18587968,
  'nav_price_updated_at': '2026-12-11T21:30:47Z',
  'nav_gap_pct': 0.538},
 {'symbol': 'MSFTc',
  'address': '0xB200000000000000000000Ab99cFa739E253872B',
  'name': 'Microsoft Corporation',
  'dex_price_usd': 443.099,
  'liquidity_usd': 426285.36,
  'volume_24h_usd': 1390575.24,
  'nav_price_usd': 441.79749638,
  'nav_price_updated_at': '2026-12-12T00:59:27Z',
  'nav_gap_pct': 0.295},
 {'symbol': 'MSTRc',
  'address': '0xb2000000000000000000004884b426556b92883d',
  'name': 'Strategy Inc.',
  'dex_price_usd': 62.35,
  'liquidity_usd': 26516.23,
  'volume_24h_usd': 158.71,
  'nav_price_usd': 61.515,
  'nav_price_updated_at': '2026-12-12T00:06:10Z',
  'nav_gap_pct': 1.357},
 {'symbol': 'NVDAc',
  'address': '0xb20000000000000000000078ee7ce2fE4908108C',
  'name': 'NVIDIA Corporation',
  'dex_price_usd': 128.76,
  'liquidity_usd': 4435013.68,
  'volume_24h_usd': 21161989.87,
  'nav_price_usd': 127.97880785,
  'nav_price_updated_at': '2026-12-11T21:10:28Z',
  'nav_gap_pct': 0.61},
 {'symbol': 'SNDKc',
  'address': '0xb200000000000000000000397293Cb8cda9a10c5',
  'name': 'Sandisk Corporation',
  'dex_price_usd': 697.6,
  'liquidity_usd': 1312720.86,
  'volume_24h_usd': 13292916.84,
  'nav_price_usd': 689.83999992,
  'nav_price_updated_at': '2026-12-12T00:55:32Z',
  'nav_gap_pct': 1.125},
 {'symbol': 'SPCXc',
  'address': '0xb2000000000000000000007b9fcbd005511aCBd5',
  'name': 'Space Exploration Technologies Corp.',
  'dex_price_usd': 144.83,
  'liquidity_usd': 1231226.24,
  'volume_24h_usd': 7210125.57,
  'nav_price_usd': 144.338,
  'nav_price_updated_at': '2026-12-12T00:57:54Z',
  'nav_gap_pct': 0.341},
 {'symbol': 'TSLAc',
  'address': '0xb2000000000000000000001e800a7f5189430cD0',
  'name': 'Tesla Inc.',
  'dex_price_usd': 352.33,
  'liquidity_usd': 40451.4,
  'volume_24h_usd': 1397.42,
  'nav_price_usd': 350.40999999,
  'nav_price_updated_at': '2026-12-11T23:14:56Z',
  'nav_gap_pct': 0.548}]

COINBASE_URL = "https://api.coinbase.com/v1/tokenized-stocks?page_size=500"
DEX_URL = "https://api.dexscreener.com/latest/dex/tokens/{address}"
LIQ_FLOOR, VOL_FLOOR = 50_000, 25_000  # StockLens floors (13 Dec threat model)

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


def _get_json(url, timeout=6):
    resp = requests.get(url, headers={"User-Agent": "stocklens-nav-gap-agent", "Accept": "application/json"}, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def _fetch_coinbase_tokens():
    # Coinbase paginates by cursor, not page number: follow
    # next_page_token -> page_token until omitted (fixed 15 Dec 2026;
    # first-page-only missed every token past the first 500).
    tokens, seen, page_token = [], set(), None
    for _ in range(20):
        url = COINBASE_URL
        if page_token:
            url += "&page_token=" + quote(page_token, safe="")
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
    def fetch_dex(item):
        symbol, address = item
        try:
            return address, _get_json(DEX_URL.format(address=address))
        except Exception:
            return address, {"pairs": []}

    with ThreadPoolExecutor(max_workers=11) as pool:
        tokens_future = pool.submit(_fetch_coinbase_tokens)
        dex_payloads = dict(pool.map(fetch_dex, HEADLINE))
        tokens = tokens_future.result(timeout=15)
    return rows_from_live_payloads(tokens, dex_payloads)


def load_sample():
    return [dict(r) for r in SAMPLE_ROWS]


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

# --- Agentverse hosted agent (platform provides identity; no seed/port/mailbox) ---
agent = Agent()
protocol = Protocol(spec=chat_protocol_spec)


@protocol.on_message(ChatMessage)
async def handle(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(
        sender,
        ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id
        ),
    )
    text = "".join(c.text for c in msg.content if isinstance(c, TextContent))
    try:
        # Live HTTP tool execution; keep it off the agent event loop.
        reply = await asyncio.wait_for(
            asyncio.to_thread(answer, text or "widest gaps"), timeout=30
        )
    except Exception:
        reply = answer(text or "widest gaps", rows=load_sample())
    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(timezone.utc),
            msg_id=uuid4(),
            content=[TextContent(type="text", text=reply)],
        ),
    )


@protocol.on_message(ChatAcknowledgement)
async def handle_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.info(f"ack from {sender} for {msg.acknowledged_msg_id}")


agent.include(protocol, publish_manifest=True)
# Hosted runner starts the agent; do not call agent.run() here.
