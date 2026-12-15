"""
CEX (Centralized Exchange) service using CCXT async.

Supports: Binance, Bybit, Gate, Bitget, MEXC.
Provides:
 - loading all tradable USDT symbols
 - fetching tickers (prices) in bulk
 - checking deposit / withdrawal status
"""
import asyncio
import logging
import time
from typing import Any

# Fix: aiodns AsyncResolver fails on Windows.
# Force aiohttp to use ThreadedResolver before CCXT imports it.
import aiohttp.resolver
aiohttp.resolver.DefaultResolver = aiohttp.resolver.ThreadedResolver

import ccxt.async_support as ccxt

from config import CEX_EXCHANGES, MEXC_API_KEY, MEXC_SECRET

logger = logging.getLogger(__name__)


class CexService:
    """Manages async CCXT exchange instances with caching."""

    def __init__(self) -> None:
        self._exchanges: dict[str, ccxt.Exchange] = {}
        self._markets_loaded: set[str] = set()
        # Cache for fetch_currencies (heavy call), keyed by exchange_id
        self._currencies_cache: dict[str, tuple[float, dict]] = {}
        self._currencies_cache_ttl: int = 300  # 5 minutes

    # ─── Exchange lifecycle ────────────────────────────────────

    async def _get_exchange(self, exchange_id: str) -> ccxt.Exchange:
        """Get or create an exchange instance with markets loaded."""
        if exchange_id not in self._exchanges:
            klass = getattr(ccxt, exchange_id)
            opts: dict[str, Any] = {
                "enableRateLimit": True,
                "timeout": 30000,
            }
            # Add API credentials for MEXC (needed for fetch_currencies)
            if exchange_id == "mexc" and MEXC_API_KEY and MEXC_SECRET:
                opts["apiKey"] = MEXC_API_KEY
                opts["secret"] = MEXC_SECRET
            self._exchanges[exchange_id] = klass(opts)

        if exchange_id not in self._markets_loaded:
            await self._exchanges[exchange_id].load_markets()
            self._markets_loaded.add(exchange_id)
            logger.info(
                "Loaded %d markets from %s",
                len(self._exchanges[exchange_id].markets),
                exchange_id,
            )

        return self._exchanges[exchange_id]

    async def close(self) -> None:
        """Close all exchange connections."""
        for ex in self._exchanges.values():
            try:
                await ex.close()
            except Exception:
                pass
        self._exchanges.clear()
        self._markets_loaded.clear()
        self._currencies_cache.clear()
        logger.info("All CEX connections closed")

    # ─── Contract addresses ────────────────────────────────────

    # Chain mapping: MEXC network names → DexScreener chain IDs
    _NETWORK_TO_CHAIN: dict[str, str] = {
        "ERC20": "ethereum",
        "ETH": "ethereum",
        "ETHEREUM": "ethereum",
        "BSC": "bsc",
        "BEP20": "bsc",
        "BNB Smart Chain(BEP20)": "bsc",
        "ARBITRUM": "arbitrum",
        "ARB": "arbitrum",
        "Arbitrum One": "arbitrum",
        "MATIC": "polygon",
        "POLYGON": "polygon",
        "SOL": "solana",
        "SOLANA": "solana",
        "BASE": "base",
        "OPTIMISM": "optimism",
        "OP": "optimism",
        "AVAX": "avalanche",
        "AVAXC": "avalanche",
        "TRON": "tron",
        "TRC20": "tron",
        "TRX": "tron",
    }

    async def fetch_contract_map(
        self, exchange_id: str = "mexc"
    ) -> dict[str, list[dict]]:
        """
        Fetch contract addresses for all currencies on an exchange.
        Uses fetch_currencies() which requires API key for MEXC.

        Returns:
            {
                "BTC": [
                    {"address": "0xabc...", "chain": "ethereum", "network_id": "ERC20"},
                    {"address": "0xdef...", "chain": "bsc", "network_id": "BEP20"},
                ],
                "ETH": [...],
                ...
            }
        Only includes entries where we have a valid contract address and
        a recognized chain mapping.
        """
        try:
            exchange = await self._get_exchange(exchange_id)

            if not exchange.has.get("fetchCurrencies"):
                logger.warning("%s does not support fetchCurrencies", exchange_id)
                return {}

            # Check cache first
            now = time.time()
            if exchange_id in self._currencies_cache:
                cached_at, cached_data = self._currencies_cache[exchange_id]
                if now - cached_at < self._currencies_cache_ttl:
                    return self._build_contract_map(cached_data)

            logger.info("Fetching currencies from %s (authenticated)...", exchange_id)
            currencies = await exchange.fetch_currencies()
            self._currencies_cache[exchange_id] = (now, currencies)

            contract_map = self._build_contract_map(currencies)
            logger.info(
                "Got contract addresses for %d currencies from %s",
                len(contract_map), exchange_id,
            )
            return contract_map

        except Exception as exc:
            logger.error(
                "Error fetching contract map from %s: %s", exchange_id, exc,
                exc_info=True,
            )
            return {}

    def _build_contract_map(self, currencies: dict) -> dict[str, list[dict]]:
        """Parse CCXT currencies dict into {symbol: [{address, chain, network_id}]}."""
        result: dict[str, list[dict]] = {}

        for symbol, cur_data in currencies.items():
            networks = cur_data.get("networks") or {}
            entries: list[dict] = []

            for net_id, net_info in networks.items():
                address = net_info.get("address") or net_info.get("contractAddress")
                if not address or address in ("", "0x", "0x0"):
                    # Try info.contractAddress from raw info
                    info = net_info.get("info", {})
                    if isinstance(info, dict):
                        address = info.get("contractAddress") or info.get("contract")
                    if not address or address in ("", "0x", "0x0"):
                        continue

                # Map network name to DexScreener chain ID
                chain = self._resolve_chain(net_id)
                if not chain:
                    continue

                entries.append({
                    "address": address.strip(),
                    "chain": chain,
                    "network_id": net_id,
                })

            if entries:
                result[symbol] = entries

        return result

    def _resolve_chain(self, network_id: str) -> str | None:
        """Map a CCXT/MEXC network ID to a DexScreener chain ID."""
        # Direct lookup
        if network_id in self._NETWORK_TO_CHAIN:
            return self._NETWORK_TO_CHAIN[network_id]
        # Case-insensitive lookup
        upper = network_id.upper()
        for key, chain in self._NETWORK_TO_CHAIN.items():
            if key.upper() == upper:
                return chain
        return None

    # ─── Symbols ───────────────────────────────────────────────

    async def get_all_cex_symbols(self) -> dict[str, list[str]]:
        """
        Scan all CEX exchanges and return a mapping:
            { "BTC": ["binance", "bybit", ...], "ETH": [...], ... }
        Only active /USDT spot pairs are included.
        """
        symbol_map: dict[str, list[str]] = {}

        async def _fetch(eid: str) -> tuple[str, list[str]]:
            try:
                exchange = await self._get_exchange(eid)
                bases: list[str] = []
                for _sym, mkt in exchange.markets.items():
                    if (
                        mkt.get("quote") == "USDT"
                        and mkt.get("spot", False) is True
                        and mkt.get("type") == "spot"
                    ):
                        base = mkt.get("base")
                        if base and base not in bases:
                            bases.append(base)
                logger.info("CEX %s: %d USDT symbols", eid, len(bases))
                return eid, bases
            except Exception as exc:
                logger.error("Error loading markets for %s: %s", eid, exc)
                return eid, []

        results = await asyncio.gather(
            *[_fetch(eid) for eid in CEX_EXCHANGES],
            return_exceptions=True,
        )

        for result in results:
            if isinstance(result, BaseException):
                logger.error("Exception in get_all_cex_symbols: %s", result)
                continue
            exchange_id, symbols = result
            for sym in symbols:
                symbol_map.setdefault(sym, []).append(exchange_id)

        logger.info("Total unique CEX symbols: %d", len(symbol_map))
        return symbol_map

    # ─── Tickers / Prices ─────────────────────────────────────

    async def fetch_all_tickers(self) -> dict[str, dict[str, Any]]:
        """
        Fetch ALL tickers from every CEX in parallel.
        Returns { exchange_id: { "BTC/USDT": ticker_dict, ... } }
        """
        result: dict[str, dict] = {}

        async def _fetch(eid: str) -> tuple[str, dict]:
            try:
                exchange = await self._get_exchange(eid)
                tickers = await exchange.fetch_tickers()
                return eid, tickers
            except Exception as exc:
                logger.error("Error fetching tickers from %s: %s", eid, exc)
                return eid, {}

        tasks = await asyncio.gather(
            *[_fetch(eid) for eid in CEX_EXCHANGES],
            return_exceptions=True,
        )

        for t in tasks:
            if isinstance(t, BaseException):
                continue
            eid, tickers = t
            result[eid] = tickers

        return result

    def extract_price(
        self, tickers: dict[str, Any], symbol: str
    ) -> float | None:
        """Extract last price for `symbol` (base currency) from tickers dict."""
        pair = f"{symbol}/USDT"
        ticker = tickers.get(pair)
        if ticker and ticker.get("last") is not None:
            return float(ticker["last"])
        return None

    # ─── Deposit / Withdrawal status ──────────────────────────

    async def get_deposit_withdraw_status(
        self, exchange_id: str, symbol: str
    ) -> dict:
        """
        Check deposit and withdrawal availability for a currency.
        Returns:
            {
                "deposit": True/False/None,
                "withdraw": True/False/None,
                "networks": { "ERC20": {"deposit": True, "withdraw": True}, ... }
            }
        Uses a 5-minute cache to avoid hammering the API.
        """
        try:
            exchange = await self._get_exchange(exchange_id)

            if not exchange.has.get("fetchCurrencies"):
                return {"deposit": None, "withdraw": None, "networks": {}}

            # Check cache
            now = time.time()
            if exchange_id in self._currencies_cache:
                cached_at, cached_data = self._currencies_cache[exchange_id]
                if now - cached_at < self._currencies_cache_ttl:
                    return self._parse_currency(cached_data, symbol)

            currencies = await exchange.fetch_currencies()
            self._currencies_cache[exchange_id] = (now, currencies)
            return self._parse_currency(currencies, symbol)

        except Exception as exc:
            logger.error(
                "Error fetching currencies from %s for %s: %s",
                exchange_id, symbol, exc,
            )
            return {"deposit": None, "withdraw": None, "networks": {}}

    @staticmethod
    def _parse_currency(currencies: dict, symbol: str) -> dict:
        if symbol not in currencies:
            return {"deposit": None, "withdraw": None, "networks": {}}

        cur = currencies[symbol]
        networks: dict[str, dict] = {}
        if cur.get("networks"):
            for net_id, net in cur["networks"].items():
                networks[net_id] = {
                    "deposit": net.get("deposit"),
                    "withdraw": net.get("withdraw"),
                    "active": net.get("active"),
                    "fee": net.get("fee"),
                }

        return {
            "deposit": cur.get("deposit"),
            "withdraw": cur.get("withdraw"),
            "active": cur.get("active"),
            "networks": networks,
        }

    async def fetch_order_book(self, exchange_id: str, symbol: str) -> dict:
        """Fetch order book for a symbol from CEX."""
        try:
            exchange = await self._get_exchange(exchange_id)
            orderbook = await exchange.fetch_order_book(f"{symbol}/USDT", limit=20)
            return orderbook
        except Exception as exc:
            logger.error("Error fetching orderbook from %s for %s: %s", exchange_id, symbol, exc)
            return {"bids": [], "asks": []}
