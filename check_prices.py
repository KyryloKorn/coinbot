import asyncio
from database.db import get_pool

async def main():
    pool = await get_pool()
    async with pool.acquire() as conn:
        count = await conn.fetchval("SELECT COUNT(*) FROM prices")
        print(f"Total prices: {count}")
        rows = await conn.fetch("SELECT coin_id, exchange, price_usd, updated_at FROM prices ORDER BY updated_at DESC LIMIT 10")
        for r in rows:
            print(f"  {r['coin_id']} | {r['exchange']} | {r['price_usd']} | {r['updated_at']}")
    await pool.close()

asyncio.run(main())
