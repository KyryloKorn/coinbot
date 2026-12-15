"""
DEX service using DexScreener public API.

Rate limit: 60 req/min (1 req/sec).
Uses a strict sequential rate limiter with exponential backoff on 429.

Endpoints used:
  - /latest/dex/search?q={symbol}        – search by symbol name
  - /latest/dex/tokens/{addresses}        – search by contract addresses (batch)
  - /latest/dex/pairs/{chain}/{address}   – get specific pair data
"""
import asyncio
import logging
import time
from dataclasses import dataclass

import aiohttp

from config import (
    DEX_CHAINS,
    DEXSCREENER_BASE_URL,
    MIN_DEX_LIQUIDITY_USD,
)

logger = logging.getLogger(__name__)


@dataclass
class DexPair:
    """Parsed DEX pair data from DexScreener."""
    chain_id: str = ""
    dex_id: str = ""
    pair_address: str = ""
    base_symbol: str = ""
    base_name: str = ""
    base_address: str = ""      # Contract address of the base token
    price_usd: float | None = None
    liquidity_usd: float | None = None
    volume_24h: float | None = None
    url: str = ""


class DexService:
    """Async client for DexScreener API with strict rate limiting."""

    # 60 req/min = 1 req/sec, we use 1.1s gap for safety
    REQUEST_INTERVAL = 1.1
    MAX_RETRIES = 3
    # Max addresses per /latest/dex/tokens/ request
    MAX_ADDRESSES_PER_BATCH = 30

    def __init__(self) -> None:
        self._session: aiohttp.ClientSession | None = None
        self._lock = asyncio.Lock()       # Ensures strictly sequential requests
        self._last_request_time: float = 0

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            )
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    async def _request(self, url: str) -> dict | list | None:
        """
        Strictly rate-limited GET request.
        - Only 1 request at a time (asyncio.Lock).
        - Waits at least REQUEST_INTERVAL between requests.
        - Retries with exponential backoff on 429.
        """
        async with self._lock:
            for attempt in range(1, self.MAX_RETRIES + 1):
                # Enforce rate limit
                now = time.monotonic()
                elapsed = now - self._last_request_time
                if elapsed < self.REQUEST_INTERVAL:
                    await asyncio.sleep(self.REQUEST_INTERVAL - elapsed)

                try:
                    session = await self._get_session()
                    async with session.get(url) as resp:
                        self._last_request_time = time.monotonic()

                        if resp.status == 200:
                            return await resp.json()

                        elif resp.status == 429:
                            # Exponential backoff: 5s, 15s, 45s
                            wait = 5 * (3 ** (attempt - 1))
                            logger.warning(
                                "DexScreener 429 rate limited (attempt %d/%d), "
                                "waiting %ds...",
                                attempt, self.MAX_RETRIES, wait,
                            )
                            await asyncio.sleep(wait)
                            continue

                        else:
                            logger.warning(
                                "DexScreener %s returned %d", url, resp.status
                            )
                            return None

                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.error("DexScreener request error: %s", exc)
                    return None

            logger.error("DexScreener max retries exceeded for %s", url)
            return None

    # ─── Parse a raw pair dict into DexPair ───────────────────

    def _parse_pair(self, p: dict) -> DexPair | None:
        """Parse a single pair dict from DexScreener into a DexPair object.
        Applies chain and liquidity filters. Returns None if filtered out."""
        chain_id = p.get("chainId", "")

        # Chain filter
        if chain_id not in DEX_CHAINS:
            return None

        # Quote currency filter: strictly USDT (to enforce USDT to USDT loops)
        quote_token = p.get("quoteToken", {})
        quote_sym = quote_token.get("symbol", "").upper()
        if quote_sym != "USDT":
            return None

        base_token = p.get("baseToken", {})
        base_sym = base_token.get("symbol", "").upper()

        # Liquidity filter
        liq = p.get("liquidity", {})
        liquidity_usd = liq.get("usd") if isinstance(liq, dict) else None
        if liquidity_usd is None or liquidity_usd < MIN_DEX_LIQUIDITY_USD:
            return None

        # Parse price
        price_usd = None
        if p.get("priceUsd"):
            try:
                price_usd = float(p["priceUsd"])
            except (ValueError, TypeError):
                pass

        # Parse volume
        volume_24h = None
        vol = p.get("volume", {})
        if isinstance(vol, dict) and vol.get("h24"):
            try:
                volume_24h = float(vol["h24"])
            except (ValueError, TypeError):
                pass

        return DexPair(
            chain_id=chain_id,
            dex_id=p.get("dexId", ""),
            pair_address=p.get("pairAddress", ""),
            base_symbol=base_sym,
            base_name=base_token.get("name", ""),
            base_address=base_token.get("address", ""),
            price_usd=price_usd,
            liquidity_usd=liquidity_usd,
            volume_24h=volume_24h,
            url=p.get("url", ""),
        )

    # ─── Search for a token by symbol ─────────────────────────

    async def search_token(self, symbol: str) -> list[DexPair]:
        """
        Search DexScreener for a token by symbol.
        Filters by:
          - allowed chains (config.DEX_CHAINS)
          - minimum liquidity (config.MIN_DEX_LIQUIDITY_USD)
          - exact symbol match (case-insensitive)
        Returns a list of DexPair sorted by liquidity desc.
        """
        url = f"{DEXSCREENER_BASE_URL}/latest/dex/search?q={symbol}"
        data = await self._request(url)

        if not data or not isinstance(data, dict):
            return []

        pairs_raw = data.get("pairs", [])
        if not pairs_raw:
            return []

        results: list[DexPair] = []
        for p in pairs_raw:
            base_token = p.get("baseToken", {})
            base_sym = base_token.get("symbol", "").upper()

            # Exact symbol match
            if base_sym != symbol.upper():
                continue

            pair = self._parse_pair(p)
            if pair:
                results.append(pair)

        # Sort by liquidity (highest first)
        results.sort(key=lambda x: x.liquidity_usd or 0, reverse=True)
        return results

    # ─── Batch search by contract addresses ───────────────────

    async def search_by_token_addresses(
        self, addresses: list[str]
    ) -> list[DexPair]:
        """
        Batch search by contract addresses using /latest/dex/tokens/{addresses}.
        Supports up to 30 addresses per request (DexScreener limit).
        Applies chain and liquidity filters.
        Returns all matching DexPairs across all addresses, sorted by liquidity.
        """
        all_results: list[DexPair] = []

        # Split into batches of MAX_ADDRESSES_PER_BATCH
        for i in range(0, len(addresses), self.MAX_ADDRESSES_PER_BATCH):
            batch = addresses[i:i + self.MAX_ADDRESSES_PER_BATCH]
            addr_str = ",".join(batch)
            url = f"{DEXSCREENER_BASE_URL}/latest/dex/tokens/{addr_str}"

            data = await self._request(url)
            if not data:
                continue

            # Response format: {"pairs": [...]}
            pairs_raw = []
            if isinstance(data, dict):
                pairs_raw = data.get("pairs", [])
            elif isinstance(data, list):
                pairs_raw = data

            for p in pairs_raw:
                pair = self._parse_pair(p)
                if pair:
                    all_results.append(pair)

        # Sort by liquidity (highest first)
        all_results.sort(key=lambda x: x.liquidity_usd or 0, reverse=True)
        return all_results

    # ─── Fetch price for a specific pair ───────────────────────

    async def get_pair_price(
        self, chain_id: str, pair_address: str
    ) -> DexPair | None:
        """Fetch current data for a specific pair."""
        url = (
            f"{DEXSCREENER_BASE_URL}/latest/dex/pairs"
            f"/{chain_id}/{pair_address}"
        )
        data = await self._request(url)

        if not data:
            return None

        # Response may have "pair" (single) or "pairs" (list)
        pair_data = data.get("pair") or (
            data.get("pairs", [None])[0] if data.get("pairs") else None
        )
        if not pair_data:
            return None

        base_token = pair_data.get("baseToken", {})
        liq = pair_data.get("liquidity", {})
        vol = pair_data.get("volume", {})

        price_usd = None
        if pair_data.get("priceUsd"):
            try:
                price_usd = float(pair_data["priceUsd"])
            except (ValueError, TypeError):
                pass

        liquidity_usd = None
        if isinstance(liq, dict) and liq.get("usd"):
            try:
                liquidity_usd = float(liq["usd"])
            except (ValueError, TypeError):
                pass

        volume_24h = None
        if isinstance(vol, dict) and vol.get("h24"):
            try:
                volume_24h = float(vol["h24"])
            except (ValueError, TypeError):
                pass

        return DexPair(
            chain_id=chain_id,
            dex_id=pair_data.get("dexId", ""),
            pair_address=pair_address,
            base_symbol=base_token.get("symbol", "").upper(),
            base_name=base_token.get("name", ""),
            base_address=base_token.get("address", ""),
            price_usd=price_usd,
            liquidity_usd=liquidity_usd,
            volume_24h=volume_24h,
            url=pair_data.get("url", ""),
        )

    # ─── Batch fetch for monitoring ──────────────────────────

    async def fetch_prices_for_pairs(
        self, pairs: list[dict]
    ) -> list[DexPair | None]:
        """
        Fetch current prices for multiple pairs in batch, grouping by chain_id
        and fetching up to 30 addresses per request.
        """
        if not pairs:
            return []

        # Map of (chain_id, pair_address_lower) -> DexPair
        results_map: dict[tuple[str, str], DexPair] = {}

        # Group addresses by chain_id
        by_chain: dict[str, list[str]] = {}
        for p in pairs:
            if not isinstance(p, dict):
                continue
            chain = p.get("chain_id")
            addr = p.get("pair_address")
            if chain and addr:
                by_chain.setdefault(chain, []).append(addr.lower())

        # Fetch in batches of 30
        for chain, addresses in by_chain.items():
            for i in range(0, len(addresses), self.MAX_ADDRESSES_PER_BATCH):
                batch = addresses[i:i + self.MAX_ADDRESSES_PER_BATCH]
                addr_str = ",".join(batch)
                url = f"{DEXSCREENER_BASE_URL}/latest/dex/pairs/{chain}/{addr_str}"

                data = await self._request(url)
                if not data:
                    continue

                pairs_raw = []
                if isinstance(data, dict):
                    if "pair" in data and data["pair"]:
                        pairs_raw = [data["pair"]]
                    else:
                        pairs_raw = data.get("pairs", [])
                elif isinstance(data, list):
                    pairs_raw = data

                for p_raw in pairs_raw:
                    pair = self._parse_pair(p_raw)
                    if pair and pair.pair_address:
                        key = (chain, pair.pair_address.lower())
                        results_map[key] = pair

        # Reconstruct results in original order
        ordered_results: list[DexPair | None] = []
        for p in pairs:
            if not isinstance(p, dict):
                ordered_results.append(None)
                continue
            chain = p.get("chain_id")
            addr = p.get("pair_address")
            if chain and addr:
                key = (chain, addr.lower())
                ordered_results.append(results_map.get(key))
            else:
                ordered_results.append(None)

        return ordered_results

