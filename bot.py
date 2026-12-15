"""
CoinBot – Telegram bot for crypto arbitrage between CEX and DEX.

Entry point: initializes all services, starts background tasks
(scanning + price monitoring), and launches Telegram polling.
"""
import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage

from config import (
    BOT_TOKEN,
    PRICE_CHECK_INTERVAL_SECONDS,
    SCAN_INTERVAL_MINUTES,
)
from database.db import init_db, close_db
from handlers import start, settings, alerts
from i18n import LanguageMiddleware
from services.cex_service import CexService
from services.dex_service import DexService
from services.scanner import Scanner
from services.price_monitor import PriceMonitor

from logging.handlers import RotatingFileHandler

# ─── Logging ───────────────────────────────────────────────

# Clear log file on startup to avoid cluttering disk space
try:
    with open("coinbot.log", "w", encoding="utf-8") as f:
        pass
except Exception:
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        RotatingFileHandler(
            "coinbot.log",
            maxBytes=10 * 1024 * 1024,  # 10 MB limit
            backupCount=1,
            encoding="utf-8",
        ),
    ],
)
logger = logging.getLogger("coinbot")

# Silence noisy libraries
logging.getLogger("ccxt").setLevel(logging.WARNING)
logging.getLogger("aiohttp").setLevel(logging.WARNING)

# ─── Global service instances (accessed by handlers) ───────

cex_service = CexService()
dex_service = DexService()

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode="HTML"),
)

scanner = Scanner(cex_service, dex_service)
price_monitor = PriceMonitor(cex_service, dex_service, bot)


# ─── Background tasks ─────────────────────────────────────

async def scan_loop() -> None:
    """Periodically scan for new coins on CEX+DEX."""
    # Initial scan on startup (small delay to let bot start)
    await asyncio.sleep(5)
    logger.info("Starting initial coin scan...")

    while True:
        try:
            stats = await scanner.scan_and_match()
            logger.info("Scan results: %s", stats)
        except Exception as exc:
            logger.error("Scan loop error: %s", exc, exc_info=True)

        # Wait before next full scan
        await asyncio.sleep(SCAN_INTERVAL_MINUTES * 60)


async def price_loop() -> None:
    """Periodically check prices and send alerts."""
    # Wait for first scan to complete (give it a head start)
    await asyncio.sleep(90)
    logger.info("Starting price monitoring loop...")

    while True:
        try:
            await price_monitor.check_prices_and_alert()
        except Exception as exc:
            logger.error("Price loop error: %s", exc, exc_info=True)

        await asyncio.sleep(PRICE_CHECK_INTERVAL_SECONDS)


async def run_scan() -> dict:
    """Helper for manual scan trigger from handlers."""
    return await scanner.scan_and_match()


# ─── Main ──────────────────────────────────────────────────

async def main() -> None:
    logger.info("=" * 50)
    logger.info("CoinBot starting...")
    logger.info("=" * 50)

    # Initialize database
    await init_db()
    logger.info("Database ready")

    # Set up dispatcher with FSM storage
    dp = Dispatcher(storage=MemoryStorage())

    # Answer each user in the language they chose
    dp.update.outer_middleware(LanguageMiddleware())

    # Register routers
    dp.include_router(start.router)
    dp.include_router(settings.router)
    dp.include_router(alerts.router)

    # Start background tasks
    scan_task = asyncio.create_task(scan_loop())
    price_task = asyncio.create_task(price_loop())

    logger.info("Background tasks started")
    logger.info(
        "Config: scan every %d min, price check every %d sec",
        SCAN_INTERVAL_MINUTES,
        PRICE_CHECK_INTERVAL_SECONDS,
    )

    try:
        # Delete webhook (in case it was set) and start polling
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("Polling started. Bot is ready!")
        await dp.start_polling(bot)
    finally:
        # Cleanup
        logger.info("Shutting down...")
        scan_task.cancel()
        price_task.cancel()

        try:
            await scan_task
        except asyncio.CancelledError:
            pass
        try:
            await price_task
        except asyncio.CancelledError:
            pass

        await cex_service.close()
        await dex_service.close()
        await close_db()
        await bot.session.close()
        logger.info("Shutdown complete")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
