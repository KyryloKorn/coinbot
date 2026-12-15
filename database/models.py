"""
CRUD helpers for coins, prices, users, and alerts.
All functions are async and acquire a connection from the pool.

Coins are uniquely identified by (contract_address, chain_id),
NOT by symbol name, to avoid mismatches between tokens with similar tickers.
"""
import json
import logging
from datetime import datetime, timedelta, timezone

from database.db import get_pool

logger = logging.getLogger(__name__)


# ──────────────────────────── COINS ────────────────────────────

async def upsert_coin(
    symbol: str,
    name: str | None,
    contract_address: str,
    chain_id: str,
    cex_exchanges: list[str],
    dex_pairs: list[dict],
) -> int:
    """Insert or update a coin. Unique by (contract_address, chain_id).
    Returns the coin id."""
    # Ensure standard Python types before dump
    while isinstance(cex_exchanges, str):
        try:
            cex_exchanges = json.loads(cex_exchanges)
        except Exception:
            break
    while isinstance(dex_pairs, str):
        try:
            dex_pairs = json.loads(dex_pairs)
        except Exception:
            break

    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO coins (symbol, name, contract_address, chain_id,
                               cex_exchanges, dex_pairs, updated_at)
            VALUES ($1, $2, $3, $4, $5::jsonb, $6::jsonb, now())
            ON CONFLICT (contract_address, chain_id) DO UPDATE SET
                symbol         = EXCLUDED.symbol,
                name           = COALESCE(EXCLUDED.name, coins.name),
                cex_exchanges  = EXCLUDED.cex_exchanges,
                dex_pairs      = EXCLUDED.dex_pairs,
                updated_at     = now()
            RETURNING id
            """,
            symbol,
            name,
            contract_address.lower(),  # normalize EVM addresses
            chain_id,
            json.dumps(cex_exchanges),
            json.dumps(dex_pairs),
        )
        return row["id"]


async def get_all_coins() -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM coins ORDER BY symbol")
        return [dict(r) for r in rows]


async def get_coin_count() -> int:
    pool = await get_pool()
    async with pool.acquire() as conn:
        return await conn.fetchval("SELECT COUNT(*) FROM coins")


async def coin_exists_by_contract(contract_address: str, chain_id: str) -> bool:
    """Check if a coin with given contract address on given chain exists."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        count = await conn.fetchval(
            "SELECT COUNT(*) FROM coins WHERE contract_address = $1 AND chain_id = $2",
            contract_address.lower(),
            chain_id,
        )
        return count > 0


async def get_existing_contracts() -> set[tuple[str, str]]:
    """Return set of (contract_address, chain_id) for all coins in DB."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT contract_address, chain_id FROM coins"
        )
        return {(r["contract_address"], r["chain_id"]) for r in rows}


async def delete_all_coins() -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM coins")


# ──────────────────────────── PRICES ────────────────────────────

async def upsert_price(
    coin_id: int,
    exchange: str,
    price_usd: float,
    volume_24h: float | None = None,
    liquidity_usd: float | None = None,
    pair_info: str | None = None,
) -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO prices (coin_id, exchange, price_usd, volume_24h,
                                liquidity_usd, pair_info, updated_at)
            VALUES ($1, $2, $3, $4, $5, $6, now())
            ON CONFLICT (coin_id, exchange) DO UPDATE SET
                price_usd     = EXCLUDED.price_usd,
                volume_24h    = EXCLUDED.volume_24h,
                liquidity_usd = EXCLUDED.liquidity_usd,
                pair_info     = EXCLUDED.pair_info,
                updated_at    = now()
            """,
            coin_id, exchange, price_usd, volume_24h, liquidity_usd, pair_info,
        )


async def get_prices_for_coin(coin_id: int) -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT * FROM prices WHERE coin_id = $1 ORDER BY price_usd",
            coin_id,
        )
        return [dict(r) for r in rows]


async def get_all_coins_with_prices() -> dict[int, dict]:
    """
    Returns a dict keyed by coin id:
    {
        1: {
            "id": 1, "symbol": "PEPE", "name": "Pepe",
            "contract_address": "0x...", "chain_id": "ethereum",
            "cex_exchanges": [...], "dex_pairs": [...],
            "prices": [
                {"exchange": "mexc", "price_usd": 0.00001, ...},
                ...
            ]
        }
    }
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT c.id, c.symbol, c.name, c.contract_address, c.chain_id,
                   c.cex_exchanges, c.dex_pairs,
                   p.exchange, p.price_usd, p.volume_24h,
                   p.liquidity_usd, p.pair_info
            FROM coins c
            JOIN prices p ON c.id = p.coin_id
            WHERE p.price_usd IS NOT NULL AND p.price_usd > 0
            ORDER BY c.symbol, p.price_usd
        """)

    coins: dict[int, dict] = {}
    for r in rows:
        cid = r["id"]
        if cid not in coins:
            cex_ex = r["cex_exchanges"]
            dex_p = r["dex_pairs"]
            # asyncpg returns jsonb as Python objects automatically
            while isinstance(cex_ex, str):
                try:
                    cex_ex = json.loads(cex_ex)
                except Exception:
                    break
            while isinstance(dex_p, str):
                try:
                    dex_p = json.loads(dex_p)
                except Exception:
                    break
            coins[cid] = {
                "id": cid,
                "symbol": r["symbol"],
                "name": r["name"],
                "contract_address": r["contract_address"],
                "chain_id": r["chain_id"],
                "cex_exchanges": cex_ex,
                "dex_pairs": dex_p,
                "prices": [],
            }
        coins[cid]["prices"].append({
            "exchange": r["exchange"],
            "price_usd": r["price_usd"],
            "volume_24h": r["volume_24h"],
            "liquidity_usd": r["liquidity_usd"],
            "pair_info": r["pair_info"],
        })

    return coins


# ──────────────────────────── USERS ────────────────────────────

async def upsert_user(telegram_id: int, min_spread_pct: float = 5.0, trade_size_usd: float = 100.0) -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO users (telegram_id, min_spread_pct, trade_size_usd, is_active)
            VALUES ($1, $2, $3, TRUE)
            ON CONFLICT (telegram_id) DO NOTHING
            """,
            telegram_id, min_spread_pct, trade_size_usd,
        )


async def get_user(telegram_id: int) -> dict | None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM users WHERE telegram_id = $1", telegram_id
        )
        return dict(row) if row else None


async def update_user_spread(telegram_id: int, min_spread_pct: float) -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE users SET min_spread_pct = $1 WHERE telegram_id = $2",
            min_spread_pct, telegram_id,
        )


async def update_user_trade_size(telegram_id: int, trade_size_usd: float) -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE users SET trade_size_usd = $1 WHERE telegram_id = $2",
            trade_size_usd, telegram_id,
        )


async def update_user_lang(telegram_id: int, lang: str) -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE users SET lang = $1 WHERE telegram_id = $2",
            lang, telegram_id,
        )


async def toggle_user_active(telegram_id: int) -> bool | None:
    """Toggle alerts on/off. Returns the new state."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE users SET is_active = NOT is_active
            WHERE telegram_id = $1
            RETURNING is_active
            """,
            telegram_id,
        )
        return row["is_active"] if row else None


async def get_active_users() -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM users WHERE is_active = TRUE")
        return [dict(r) for r in rows]


# ──────────────────────────── ALERTS ────────────────────────────

async def log_alert(user_id: int, coin_symbol: str, spread_pct: float) -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO alerts_log (user_id, coin_symbol, spread_pct) VALUES ($1, $2, $3)",
            user_id, coin_symbol, spread_pct,
        )


async def was_alert_sent_recently(
    user_id: int, coin_symbol: str, cooldown_seconds: int
) -> bool:
    pool = await get_pool()
    async with pool.acquire() as conn:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=cooldown_seconds)
        count = await conn.fetchval(
            """
            SELECT COUNT(*) FROM alerts_log
            WHERE user_id = $1 AND coin_symbol = $2 AND sent_at > $3
            """,
            user_id, coin_symbol, cutoff,
        )
        return count > 0


async def get_coin_with_prices(coin_id: int) -> dict | None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        coin_row = await conn.fetchrow("SELECT * FROM coins WHERE id = $1", coin_id)
        if not coin_row:
            return None
            
        price_rows = await conn.fetch(
            "SELECT * FROM prices WHERE coin_id = $1 AND price_usd IS NOT NULL AND price_usd > 0 ORDER BY price_usd",
            coin_id
        )
        
        cex_ex = coin_row["cex_exchanges"]
        dex_p = coin_row["dex_pairs"]
        while isinstance(cex_ex, str):
            try:
                cex_ex = json.loads(cex_ex)
            except Exception:
                break
        while isinstance(dex_p, str):
            try:
                dex_p = json.loads(dex_p)
            except Exception:
                break
                
        return {
            "id": coin_row["id"],
            "symbol": coin_row["symbol"],
            "name": coin_row["name"],
            "contract_address": coin_row["contract_address"],
            "chain_id": coin_row["chain_id"],
            "cex_exchanges": cex_ex,
            "dex_pairs": dex_p,
            "prices": [dict(r) for r in price_rows]
        }
