"""
PostgreSQL database connection and schema initialization via asyncpg.
"""
import asyncpg
import logging

from config import DATABASE_URL

logger = logging.getLogger(__name__)

# Global connection pool
_pool: asyncpg.Pool | None = None


async def init_db() -> asyncpg.Pool:
    """Create the connection pool and ensure all tables exist."""
    global _pool
    _pool = await asyncpg.create_pool(DATABASE_URL, min_size=2, max_size=10)

    async with _pool.acquire() as conn:
        await conn.execute("""
            -- Tracked coins (intersection of CEX and DEX)
            -- Unique by contract_address (primary matching key)
            CREATE TABLE IF NOT EXISTS coins (
                id                SERIAL PRIMARY KEY,
                symbol            TEXT NOT NULL,
                name              TEXT,
                contract_address  TEXT NOT NULL,
                chain_id          TEXT NOT NULL,
                cex_exchanges     JSONB DEFAULT '[]'::jsonb,
                dex_pairs         JSONB DEFAULT '[]'::jsonb,
                created_at        TIMESTAMPTZ DEFAULT now(),
                updated_at        TIMESTAMPTZ DEFAULT now(),
                UNIQUE(contract_address, chain_id)
            );

            -- Latest prices per exchange
            CREATE TABLE IF NOT EXISTS prices (
                id            SERIAL PRIMARY KEY,
                coin_id       INTEGER NOT NULL REFERENCES coins(id) ON DELETE CASCADE,
                exchange      TEXT NOT NULL,
                price_usd     DOUBLE PRECISION,
                volume_24h    DOUBLE PRECISION,
                liquidity_usd DOUBLE PRECISION,
                pair_info     TEXT,
                updated_at    TIMESTAMPTZ DEFAULT now(),
                UNIQUE(coin_id, exchange)
            );

            -- Bot users and their settings
            CREATE TABLE IF NOT EXISTS users (
                telegram_id    BIGINT PRIMARY KEY,
                min_spread_pct DOUBLE PRECISION DEFAULT 5.0,
                trade_size_usd DOUBLE PRECISION DEFAULT 100.0,
                is_active      BOOLEAN DEFAULT TRUE,
                created_at     TIMESTAMPTZ DEFAULT now()
            );

            -- Alter table to add trade_size_usd if table was created before
            ALTER TABLE users ADD COLUMN IF NOT EXISTS trade_size_usd DOUBLE PRECISION DEFAULT 100.0;

            -- Interface language: 'ru' or 'en'
            ALTER TABLE users ADD COLUMN IF NOT EXISTS lang TEXT DEFAULT 'ru';

            -- Alert history (for cooldown / deduplication)
            CREATE TABLE IF NOT EXISTS alerts_log (
                id          SERIAL PRIMARY KEY,
                user_id     BIGINT REFERENCES users(telegram_id),
                coin_symbol TEXT NOT NULL,
                spread_pct  DOUBLE PRECISION,
                sent_at     TIMESTAMPTZ DEFAULT now()
            );

            -- Indexes for faster lookups
            CREATE INDEX IF NOT EXISTS idx_prices_coin_id
                ON prices(coin_id);
            CREATE INDEX IF NOT EXISTS idx_alerts_user_coin_time
                ON alerts_log(user_id, coin_symbol, sent_at);
            CREATE INDEX IF NOT EXISTS idx_coins_symbol
                ON coins(symbol);
            CREATE INDEX IF NOT EXISTS idx_coins_contract
                ON coins(contract_address);
        """)

    logger.info("Database tables initialized")
    return _pool


async def get_pool() -> asyncpg.Pool:
    """Return the existing pool or create one lazily."""
    global _pool
    if _pool is None:
        _pool = await init_db()
    return _pool


async def close_db() -> None:
    """Gracefully close the connection pool."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
        logger.info("Database connection pool closed")
