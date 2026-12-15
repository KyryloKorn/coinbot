# CoinBot – CEX/DEX arbitrage alerts for Telegram

An asynchronous Telegram bot that watches the same tokens on centralized exchanges (CEX) and decentralized exchanges (DEX) and notifies you when the price spread between them exceeds your threshold.

**Stack:** Python · aiogram 3 · asyncio · asyncpg · PostgreSQL · ccxt · aiohttp

## How it works

1. **Scanner** collects USDT pairs from CEX exchanges (Binance, Bybit, Gate, Bitget, MEXC via `ccxt`), gets their contract addresses and looks them up on [DexScreener](https://dexscreener.com) by contract address (Ethereum, BSC, Polygon, Solana, Avalanche, Tron). Coins are matched by `(contract_address, chain)`, never by name, and only tokens listed on at least one CEX **and** one DEX are stored. Stablecoins, wrapped and leveraged tokens are skipped.
2. **Price monitor** periodically fetches CEX prices in bulk and DEX prices per pair, stores them in PostgreSQL, and calculates spreads.
3. **Alerts** are sent to every active user whose minimum spread and trade size are satisfied. A cooldown prevents repeated alerts for the same coin.
4. **Telegram UI**: inline-keyboard menu, per-user settings (minimum spread, trade size) via FSM dialogs, current spreads (`/spreads`), status screen, manual rescan, switch between Russian and English.

## Project structure

```
bot.py                 entry point: wires services, starts background tasks and polling
config.py              settings loaded from .env
database/
  db.py                connection pool and schema creation (coins, prices, users, alerts_log)
  models.py            all SQL queries (asyncpg)
services/
  cex_service.py       CEX data through ccxt
  dex_service.py       DexScreener client
  scanner.py           CEX <-> DEX coin matching
  price_monitor.py     price refresh, spread calculation, alerting
handlers/              aiogram routers: start, settings, alerts
keyboards/             inline keyboards
i18n.py, locales/      translations (RU default, EN)
```

## Getting started

Requires Python 3.11+ and a running PostgreSQL.

```bash
git clone https://github.com/KyryloKorn/coinbot.git
cd coinbot
python -m venv venv
venv\Scripts\activate        # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env         # Windows: copy .env.example .env
# edit .env: set BOT_TOKEN (from @BotFather) and DATABASE_URL

createdb coinbot             # or create the database any other way
python bot.py
```

Tables are created automatically on first start.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `BOT_TOKEN` | – | Telegram bot token from @BotFather |
| `DATABASE_URL` | `postgresql://postgres:postgres@localhost:5432/coinbot` | PostgreSQL connection string |
| `SCAN_INTERVAL_MINUTES` | 60 | How often to rescan exchanges for new coins |
| `PRICE_CHECK_INTERVAL_SECONDS` | 60 | How often to refresh prices and spreads |
| `MIN_DEX_LIQUIDITY_USD` | 100 | Ignore DEX pairs with lower liquidity |
| `ALERT_COOLDOWN_SECONDS` | 300 | Minimum delay between alerts for one coin |
| `MEXC_API_KEY`, `MEXC_SECRET` | empty | Optional, used to fetch contract addresses |

## Disclaimer

The bot only reports price differences. It does not trade and is not financial advice; real arbitrage must account for fees, slippage, liquidity and transfer times.
