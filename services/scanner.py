"""
Scanner – discovers coins that exist on BOTH CEX and DEX exchanges.

Matching logic (contract-based):
  1. Fetch all USDT-traded symbols from CEX exchanges.
  2. Fetch contract addresses for each symbol from CEX (via MEXC API).
  3. Search DexScreener by CONTRACT ADDRESS (batch endpoint).
  4. Match by (contract_address, chain_id) — exact matching, no name guessing.
  5. If a coin is found on >= 1 CEX AND >= 1 DEX → save to DB.

Incremental: skips (contract_address, chain_id) pairs already in DB.
"""
import asyncio
import logging

from database import models
from services.cex_service import CexService
from services.dex_service import DexService

logger = logging.getLogger(__name__)

# Symbols to skip (stablecoins, wrapped versions, exchange tokens, etc.)
SKIP_SYMBOLS = {
    # Stablecoins
    "USDT", "USDC", "BUSD", "DAI", "TUSD", "USDP", "USDD", "FDUSD",
    "FRAX", "LUSD", "CRVUSD", "GHO", "PYUSD", "USDB", "USD0", "CUSD",
    "EURC", "EURS", "EURT",
    # Wrapped native tokens (already have the base token)
    "WBTC", "WETH", "WBNB", "WMATIC", "WAVAX", "WSOL", "WTRX",
    # Leveraged tokens
    "BTCUP", "BTCDOWN", "ETHUP", "ETHDOWN", "BNBUP", "BNBDOWN",
    # Exchange-specific
    "BFUSD", "SOLVBTC", "BETH",
}


class Scanner:
    def __init__(self, cex: CexService, dex: DexService) -> None:
        self.cex = cex
        self.dex = dex
        self._is_scanning = False

    @property
    def is_scanning(self) -> bool:
        return self._is_scanning

    async def scan_and_match(self) -> dict:
        """
        Full scan: find all coins present on both CEX and DEX.
        Uses contract addresses from CEX API for exact matching on DexScreener.
        Returns stats dict.
        """
        if self._is_scanning:
            logger.warning("Scan already in progress, skipping")
            return {"total_cex_symbols": 0, "matched": 0, "skipped": 0}

        self._is_scanning = True
        stats = {
            "total_cex_symbols": 0,
            "matched": 0,
            "skipped": 0,
            "errors": 0,
            "already_in_db": 0,
            "no_contracts": 0,
        }

        try:
            # ── Step 1: Get all USDT symbols from CEX ──
            logger.info("Step 1: Fetching symbols from CEX exchanges...")
            cex_symbol_map = await self.cex.get_all_cex_symbols()
            stats["total_cex_symbols"] = len(cex_symbol_map)
            logger.info(
                "Found %d unique symbols across CEX exchanges",
                len(cex_symbol_map),
            )

            # ── Step 2: Filter out stablecoins and junk ──
            filtered_symbols = {
                sym: exchanges
                for sym, exchanges in cex_symbol_map.items()
                if sym.upper() not in SKIP_SYMBOLS
                and len(sym) >= 2
                and not sym.endswith("3L")
                and not sym.endswith("3S")
                and not sym.endswith("5L")
                and not sym.endswith("5S")
            }
            skipped_by_filter = len(cex_symbol_map) - len(filtered_symbols)
            stats["skipped"] += skipped_by_filter
            logger.info(
                "After filtering: %d symbols (skipped %d stablecoins/junk)",
                len(filtered_symbols),
                skipped_by_filter,
            )

            # ── Step 3: Fetch contract addresses from MEXC API ──
            logger.info("Step 3: Fetching contract addresses from MEXC API...")
            contract_map = await self.cex.fetch_contract_map("mexc")
            logger.info(
                "Got contracts for %d currencies from MEXC",
                len(contract_map),
            )

            # ── Step 4: Build list of (symbol, address, chain) to search ──
            existing_contracts = await models.get_existing_contracts()
            logger.info(
                "%d contracts already in DB",
                len(existing_contracts),
            )

            # Collect all addresses to search, grouped by symbol
            search_items: list[dict] = []
            for symbol in filtered_symbols:
                contracts = contract_map.get(symbol, [])
                if not contracts:
                    stats["no_contracts"] += 1
                    continue

                for contract_info in contracts:
                    addr = contract_info["address"]
                    chain = contract_info["chain"]

                    # Skip if already in DB
                    if (addr.lower(), chain) in existing_contracts:
                        stats["already_in_db"] += 1
                        continue

                    search_items.append({
                        "symbol": symbol,
                        "cex_exchanges": filtered_symbols[symbol],
                        "address": addr,
                        "chain": chain,
                        "network_id": contract_info["network_id"],
                    })

            logger.info(
                "Step 4: %d new contract addresses to search on DexScreener "
                "(%d symbols have no contracts, %d already in DB)",
                len(search_items),
                stats["no_contracts"],
                stats["already_in_db"],
            )

            if not search_items:
                logger.info("No new contracts to search, scan complete")
                return stats

            # ── Step 5: Batch search on DexScreener by contract address ──
            logger.info(
                "Step 5: Searching %d addresses on DexScreener in batches...",
                len(search_items),
            )

            # Process in batches of 30 (DexScreener limit)
            batch_size = 30
            for batch_start in range(0, len(search_items), batch_size):
                batch = search_items[batch_start:batch_start + batch_size]
                addresses = [item["address"] for item in batch]

                # Create a lookup: address → item info
                addr_lookup: dict[str, list[dict]] = {}
                for item in batch:
                    addr_lower = item["address"].lower()
                    addr_lookup.setdefault(addr_lower, []).append(item)

                try:
                    dex_pairs = await self.dex.search_by_token_addresses(addresses)

                    if not dex_pairs:
                        logger.debug(
                            "Batch %d-%d: no DEX pairs found",
                            batch_start, batch_start + len(batch),
                        )
                        continue

                    # Group pairs by (base_address, chain_id)
                    pair_groups: dict[tuple[str, str], list] = {}
                    for pair in dex_pairs:
                        if not pair.base_address:
                            continue
                        key = (pair.base_address.lower(), pair.chain_id)
                        pair_groups.setdefault(key, []).append(pair)

                    # Save matched coins
                    for (addr_lower, chain_id), pairs in pair_groups.items():
                        # Find the original search item
                        items = addr_lookup.get(addr_lower, [])
                        if not items:
                            continue

                        # Use info from the first matching search item
                        item = items[0]

                        # Skip if this contract was added in this scan already
                        if (addr_lower, chain_id) in existing_contracts:
                            continue

                        # Best pair = highest liquidity
                        best_pair = max(
                            pairs, key=lambda p: p.liquidity_usd or 0
                        )

                        # Build dex_pairs data for DB
                        dex_pairs_data = []
                        for p in pairs:
                            dex_pairs_data.append({
                                "chain_id": p.chain_id,
                                "dex_id": p.dex_id,
                                "pair_address": p.pair_address,
                                "base_address": p.base_address,
                                "liquidity_usd": p.liquidity_usd,
                                "url": p.url,
                            })

                        try:
                            await models.upsert_coin(
                                symbol=item["symbol"],
                                name=best_pair.base_name or None,
                                contract_address=addr_lower,
                                chain_id=chain_id,
                                cex_exchanges=item["cex_exchanges"],
                                dex_pairs=dex_pairs_data,
                            )
                            existing_contracts.add((addr_lower, chain_id))
                            stats["matched"] += 1

                            logger.debug(
                                "Saved %s [%s on %s]: CEX=%s, contract=%s",
                                item["symbol"],
                                best_pair.base_name,
                                chain_id,
                                item["cex_exchanges"],
                                addr_lower[:10] + "...",
                            )
                        except Exception as exc:
                            logger.error(
                                "Error saving %s (%s/%s): %s",
                                item["symbol"], chain_id, addr_lower[:10], exc,
                            )
                            stats["errors"] += 1

                except Exception as exc:
                    logger.error(
                        "Error searching batch %d-%d on DexScreener: %s",
                        batch_start, batch_start + len(batch), exc,
                    )
                    stats["errors"] += 1

                # Progress log
                processed = min(batch_start + batch_size, len(search_items))
                logger.info(
                    "Scan progress: %d/%d addresses "
                    "(matched: %d, errors: %d)",
                    processed, len(search_items),
                    stats["matched"], stats["errors"],
                )

            logger.info(
                "Scan complete: %d matched, %d skipped, %d errors, "
                "%d already in DB, %d no contracts, %d total CEX symbols",
                stats["matched"],
                stats["skipped"],
                stats["errors"],
                stats["already_in_db"],
                stats["no_contracts"],
                stats["total_cex_symbols"],
            )

        except Exception as exc:
            logger.error("Fatal error during scan: %s", exc, exc_info=True)
        finally:
            self._is_scanning = False

        return stats
