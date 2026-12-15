import os
from dotenv import load_dotenv

load_dotenv()

# --- Telegram ---
BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN is required. Set it in .env file.")

# --- Database ---
DATABASE_URL: str = os.getenv(
    "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/coinbot"
)

# --- Intervals ---
SCAN_INTERVAL_MINUTES: int = int(os.getenv("SCAN_INTERVAL_MINUTES", "60"))
PRICE_CHECK_INTERVAL_SECONDS: int = int(os.getenv("PRICE_CHECK_INTERVAL_SECONDS", "60"))

# --- Filters ---
MIN_DEX_LIQUIDITY_USD: float = float(os.getenv("MIN_DEX_LIQUIDITY_USD", "100"))
ALERT_COOLDOWN_SECONDS: int = int(os.getenv("ALERT_COOLDOWN_SECONDS", "300"))

# --- MEXC API (for fetching contract addresses) ---
MEXC_API_KEY: str = os.getenv("MEXC_API_KEY", "")
MEXC_SECRET: str = os.getenv("MEXC_SECRET", "")

# --- CEX exchanges supported via CCXT ---
CEX_EXCHANGES: list[str] = ["binance", "bybit", "gate", "bitget", "mexc"]

# --- DEX chains to scan on DexScreener ---
DEX_CHAINS: list[str] = [
    "ethereum", "bsc", "polygon", "solana",
    "avalanche", "tron",
]

# --- DexScreener ---
DEXSCREENER_BASE_URL: str = "https://api.dexscreener.com"
