"""
Price Monitor – periodically fetches prices, calculates spreads,
and sends Telegram alerts when a spread exceeds the user's threshold.

Works with contract-based coin records:
  - Each coin in DB has a unique (contract_address, chain_id)
  - CEX prices fetched by symbol (from coin.symbol field)
  - DEX prices fetched by pair address (from coin.dex_pairs)
  - Spreads calculated between all price sources for the same coin
"""
import asyncio
import json
import logging
import time
from dataclasses import dataclass

from aiogram import Bot

from config import ALERT_COOLDOWN_SECONDS, CEX_EXCHANGES
from database import models
from services.cex_service import CexService
from services.dex_service import DexService
from i18n import t, use_lang

logger = logging.getLogger(__name__)


def get_trade_url(exchange: str, symbol: str, pair_info: str | None = None) -> str:
    exchange_lower = exchange.lower()
    if exchange_lower.startswith("dex_"):
        return pair_info or f"https://dexscreener.com/search?q={symbol}"
    
    # CEX urls
    if "mexc" in exchange_lower:
        return f"https://www.mexc.com/exchange/{symbol}_USDT"
    elif "binance" in exchange_lower:
        return f"https://www.binance.com/en/trade/{symbol}_USDT"
    elif "bybit" in exchange_lower:
        return f"https://www.bybit.com/trade/usdt/{symbol}"
    elif "gate" in exchange_lower:
        return f"https://www.gate.io/trade/{symbol}_USDT"
    elif "bitget" in exchange_lower:
        return f"https://www.bitget.com/spot/{symbol}USDT"
    
    return f"https://dexscreener.com/search?q={symbol}"


@dataclass
class SpreadInfo:
    """Result of a spread calculation for a single coin."""
    coin_id: int
    symbol: str
    name: str | None
    contract_address: str
    chain_id: str
    min_exchange: str
    min_price: float
    max_exchange: str
    max_price: float
    spread_pct: float
    all_prices: list[dict]
    dex_pairs: list[dict]
    effective_spread_pct: float | None = None
    effective_min_price: float | None = None
    effective_max_price: float | None = None
    profit_usd: float | None = None
    trade_size_usd: float | None = None
    cex_fee_tokens: float | None = None
    cex_fee_usd: float | None = None
    tokens_bought: float | None = None
    tokens_sold: float | None = None
    orderbook_levels_buy: list[list[float]] | None = None
    orderbook_levels_sell: list[list[float]] | None = None


class PriceMonitor:
    def __init__(
        self, cex: CexService, dex: DexService, bot: Bot
    ) -> None:
        self.cex = cex
        self.dex = dex
        self.bot = bot
        self._is_running = False
        self._orderbooks_cache: dict[str, tuple[float, dict]] = {}
        self._cached_user_spreads: dict[int, tuple[float, float, list[SpreadInfo]]] = {}

    @property
    def is_running(self) -> bool:
        return self._is_running

    async def check_prices_and_alert(self) -> list[SpreadInfo]:
        """
        Main monitoring cycle:
        1. Load all tracked coins from DB.
        2. Fetch current CEX prices (bulk, all exchanges at once).
        3. Fetch current DEX prices (per-pair).
        4. Save prices to DB.
        5. Calculate spreads.
        6. Alert users whose threshold is met.
        """
        if self._is_running:
            logger.warning("Price check already in progress")
            return []

        self._is_running = True
        spreads: list[SpreadInfo] = []

        try:
            coins = await models.get_all_coins()
            if not coins:
                logger.info("No coins in DB, skipping price check")
                return []

            logger.info("Checking prices for %d coins...", len(coins))

            # ── Step 1: Bulk fetch CEX tickers ──
            all_tickers = await self.cex.fetch_all_tickers()

            # ── Step 2: Fetch DEX prices for stored pairs ──
            # Collect all pair requests
            dex_requests: list[dict] = []
            dex_request_mapping: list[tuple[int, str]] = []  # (coin_id, label)
            for coin in coins:
                dex_pairs = coin.get("dex_pairs", [])
                while isinstance(dex_pairs, str):
                    try:
                        dex_pairs = json.loads(dex_pairs)
                    except Exception:
                        break
                if not isinstance(dex_pairs, list):
                    continue
                for pair in dex_pairs:
                    if not isinstance(pair, dict):
                        continue
                    if pair.get("chain_id") and pair.get("pair_address"):
                        dex_requests.append(pair)
                        label = f"dex_{pair['chain_id']}_{pair.get('dex_id', 'unknown')}"
                        dex_request_mapping.append((coin["id"], label))

            # Fetch DEX prices sequentially (rate limited)
            dex_results = []
            if dex_requests:
                dex_results = await self.dex.fetch_prices_for_pairs(dex_requests)

            # ── Step 3: Save prices to DB and calculate spreads ──
            for coin in coins:
                coin_id = coin["id"]
                symbol = coin["symbol"]
                contract_address = coin.get("contract_address", "")
                chain_id = coin.get("chain_id", "")

                cex_exchanges = coin.get("cex_exchanges", [])
                while isinstance(cex_exchanges, str):
                    try:
                        cex_exchanges = json.loads(cex_exchanges)
                    except Exception:
                        break
                if not isinstance(cex_exchanges, list):
                    cex_exchanges = []

                dex_pairs_data = coin.get("dex_pairs", [])
                while isinstance(dex_pairs_data, str):
                    try:
                        dex_pairs_data = json.loads(dex_pairs_data)
                    except Exception:
                        break
                if not isinstance(dex_pairs_data, list):
                    dex_pairs_data = []

                price_entries: list[dict] = []

                # CEX prices
                for eid in cex_exchanges:
                    if eid in all_tickers:
                        price = self.cex.extract_price(all_tickers[eid], symbol)
                        if price and price > 0:
                            await models.upsert_price(
                                coin_id=coin_id,
                                exchange=eid,
                                price_usd=price,
                            )
                            price_entries.append({
                                "exchange": eid,
                                "price_usd": price,
                                "type": "cex",
                            })

                # DEX prices
                for i, (cid, label) in enumerate(dex_request_mapping):
                    if cid != coin_id:
                        continue
                    if i < len(dex_results) and dex_results[i] is not None:
                        pair_result = dex_results[i]
                        if pair_result.price_usd and pair_result.price_usd > 0:
                            await models.upsert_price(
                                coin_id=coin_id,
                                exchange=label,
                                price_usd=pair_result.price_usd,
                                volume_24h=pair_result.volume_24h,
                                liquidity_usd=pair_result.liquidity_usd,
                                pair_info=pair_result.url,
                            )
                            price_entries.append({
                                "exchange": label,
                                "price_usd": pair_result.price_usd,
                                "volume_24h": pair_result.volume_24h,
                                "liquidity_usd": pair_result.liquidity_usd,
                                "type": "dex",
                                "pair_info": pair_result.url,
                            })

                # Calculate spread
                if len(price_entries) >= 2:
                    spread = self._calculate_spread(
                        coin_id, symbol, coin.get("name"),
                        contract_address, chain_id,
                        price_entries, dex_pairs_data,
                    )
                    if spread:
                        spreads.append(spread)

            # ── Pre-fetch CEX orderbooks for candidates ──
            for spread in spreads:
                if spread.spread_pct >= 1.5:
                    if not spread.min_exchange.startswith("dex_"):
                        await self._get_orderbook_cached(spread.min_exchange, spread.symbol)
                    if not spread.max_exchange.startswith("dex_"):
                        await self._get_orderbook_cached(spread.max_exchange, spread.symbol)

            # ── Pre-calculate and cache spreads for active users ──
            try:
                active_users = await models.get_active_users()
                now = time.time()
                for user in active_users:
                    uid = user["telegram_id"]
                    trade_size_usd = user.get("trade_size_usd") or 100.0
                    
                    # Compute effective spreads for this user's trade size using the top 30 raw candidates
                    raw_candidates = sorted(spreads, key=lambda s: s.spread_pct, reverse=True)[:30]
                    user_spreads = []
                    for s in raw_candidates:
                        s_eff = await self._calculate_effective_spread(s, trade_size_usd)
                        if s_eff and s_eff.effective_spread_pct and s_eff.effective_spread_pct > 0:
                            user_spreads.append(s_eff)
                    
                    user_spreads.sort(key=lambda s: s.effective_spread_pct or 0, reverse=True)
                    self._cached_user_spreads[uid] = (now, trade_size_usd, user_spreads)
            except Exception as e:
                logger.error("Error pre-calculating user spreads cache: %s", e)

            # ── Step 4: Send alerts ──
            if spreads:
                spreads.sort(key=lambda s: s.spread_pct, reverse=True)
                await self._send_alerts(spreads)

            logger.info(
                "Price check done: %d coins, %d with spread data",
                len(coins), len(spreads),
            )

        except Exception as exc:
            logger.error("Error in price monitor: %s", exc, exc_info=True)
        finally:
            self._is_running = False

        return spreads

    def _calculate_spread(
        self,
        coin_id: int,
        symbol: str,
        name: str | None,
        contract_address: str,
        chain_id: str,
        price_entries: list[dict],
        dex_pairs: list[dict],
    ) -> SpreadInfo | None:
        """Calculate the maximum spread between all price entries."""
        if len(price_entries) < 2:
            return None

        # Find min and max
        min_entry = min(price_entries, key=lambda e: e["price_usd"])
        max_entry = max(price_entries, key=lambda e: e["price_usd"])

        min_price = min_entry["price_usd"]
        max_price = max_entry["price_usd"]

        if min_price <= 0:
            return None

        spread_pct = ((max_price - min_price) / min_price) * 100

        # Filter out spreads > 100% (unrealistic/broken)
        if spread_pct > 100.0:
            return None

        return SpreadInfo(
            coin_id=coin_id,
            symbol=symbol,
            name=name,
            contract_address=contract_address,
            chain_id=chain_id,
            min_exchange=min_entry["exchange"],
            min_price=min_price,
            max_exchange=max_entry["exchange"],
            max_price=max_price,
            spread_pct=round(spread_pct, 2),
            all_prices=price_entries,
            dex_pairs=dex_pairs,
        )

    async def _send_alerts(self, spreads: list[SpreadInfo]) -> None:
        """Send alerts to all active users whose threshold is met."""
        active_users = await models.get_active_users()
        if not active_users:
            return

        for user in active_users:
            uid = user["telegram_id"]
            threshold = user["min_spread_pct"]

            # Read from the pre-calculated cache
            cache_entry = self._cached_user_spreads.get(uid)
            if not cache_entry:
                continue

            _, _, user_spreads = cache_entry
            for spread_eff in user_spreads:
                # Check if effective spread threshold is met
                if not spread_eff.effective_spread_pct or spread_eff.effective_spread_pct < threshold:
                    continue

                # Check cooldown — use contract_address as key for dedup
                cooldown_key = f"{spread_eff.symbol}_{spread_eff.contract_address[:10]}"
                already_sent = await models.was_alert_sent_recently(
                    uid, cooldown_key, ALERT_COOLDOWN_SECONDS
                )
                if already_sent:
                    continue

                # Build and send message
                with use_lang(user.get("lang")):
                    msg = await self._format_alert(spread_eff)
                try:
                    await self.bot.send_message(
                        uid, msg, parse_mode="HTML", disable_web_page_preview=True
                    )
                    await models.log_alert(uid, cooldown_key, spread_eff.effective_spread_pct)
                    logger.info(
                        "Alert sent to %d: %s (%s) raw=%.2f%% eff=%.2f%% profit=$%.2f size=$%.1f",
                        uid, spread_eff.symbol, spread_eff.chain_id, spread_eff.spread_pct,
                        spread_eff.effective_spread_pct, spread_eff.profit_usd, spread_eff.trade_size_usd,
                    )
                except Exception as exc:
                    logger.error("Failed to send alert to %d: %s", uid, exc)

    async def _get_orderbook_cached(self, exchange_id: str, symbol: str) -> dict | None:
        """Get CEX orderbook with a 60-second caching mechanism."""
        if exchange_id.startswith("dex_"):
            return None
            
        now = time.time()
        cache_key = f"{exchange_id}_{symbol}"
        if cache_key in self._orderbooks_cache:
            cached_at, cached_ob = self._orderbooks_cache[cache_key]
            if now - cached_at < 60:
                return cached_ob
                
        # Fetch fresh orderbook
        ob = await self.cex.fetch_order_book(exchange_id, symbol)
        if ob and (ob.get("bids") or ob.get("asks")):
            self._orderbooks_cache[cache_key] = (now, ob)
            return ob
        return None

    @staticmethod
    def simulate_cex_buy(orderbook: dict, trade_size_usd: float) -> tuple[float | None, list[list[float]]]:
        """Calculate how many tokens we can buy on CEX asks with trade_size_usd (includes 0.2% fee). Returns (tokens_bought, levels_used)."""
        asks = orderbook.get("asks")
        if not asks:
            return None, []
        
        remaining_usd = trade_size_usd * 0.998  # Account for 0.2% taker fee
        total_tokens = 0.0
        levels_used = []
        for price, amount in asks:
            max_usd_at_level = price * amount
            if remaining_usd <= max_usd_at_level:
                bought = remaining_usd / price
                total_tokens += bought
                levels_used.append([price, bought])
                remaining_usd = 0.0
                break
            else:
                total_tokens += amount
                levels_used.append([price, amount])
                remaining_usd -= max_usd_at_level
        
        if remaining_usd > 0.0:
            return None, []  # Insufficient depth
        return total_tokens, levels_used

    @staticmethod
    def simulate_cex_sell(orderbook: dict, amount_tokens: float) -> tuple[float | None, list[list[float]]]:
        """Calculate how many USDT we get by selling amount_tokens on CEX bids (includes 0.2% fee). Returns (usd_received, levels_used)."""
        bids = orderbook.get("bids")
        if not bids:
            return None, []
        
        remaining_tokens = amount_tokens
        total_usd = 0.0
        levels_used = []
        for price, amount in bids:
            if remaining_tokens <= amount:
                total_usd += remaining_tokens * price
                levels_used.append([price, remaining_tokens])
                remaining_tokens = 0.0
                break
            else:
                total_usd += amount * price
                levels_used.append([price, amount])
                remaining_tokens -= amount
        
        if remaining_tokens > 0.0:
            return None, []  # Insufficient bids depth
        return total_usd * 0.998, levels_used

    @staticmethod
    def simulate_dex_buy(liquidity_usd: float, current_price: float, trade_size_usd: float) -> float | None:
        """Simulate buying on DEX AMM (Constant Product) with trade_size_usd (includes 0.3% fee)."""
        if not liquidity_usd or liquidity_usd <= 0 or not current_price or current_price <= 0:
            return None
        
        r_y = liquidity_usd / 2.0
        r_x = r_y / current_price
        
        dy_fee = trade_size_usd * 0.997  # 0.3% pool fee
        dx = r_x * (dy_fee / (r_y + dy_fee))
        return dx

    @staticmethod
    def simulate_dex_sell(liquidity_usd: float, current_price: float, amount_tokens: float) -> float | None:
        """Simulate selling amount_tokens on DEX AMM for USDT (includes 0.3% fee)."""
        if not liquidity_usd or liquidity_usd <= 0 or not current_price or current_price <= 0:
            return None
        
        r_y = liquidity_usd / 2.0
        r_x = r_y / current_price
        
        dx_fee = amount_tokens * 0.997  # 0.3% pool fee
        dy = r_y * (dx_fee / (r_x + dx_fee))
        return dy

    async def _calculate_effective_spread(self, s: SpreadInfo, trade_size_usd: float) -> SpreadInfo:
        """Calculate effective (slippage-adjusted) spread and profit for a specific trade size, taking CEX withdrawal fees and orderbook levels into account."""
        s_eff = SpreadInfo(
            coin_id=s.coin_id,
            symbol=s.symbol,
            name=s.name,
            contract_address=s.contract_address,
            chain_id=s.chain_id,
            min_exchange=s.min_exchange,
            min_price=s.min_price,
            max_exchange=s.max_exchange,
            max_price=s.max_price,
            spread_pct=s.spread_pct,
            all_prices=s.all_prices,
            dex_pairs=s.dex_pairs,
            trade_size_usd=trade_size_usd,
        )

        # ── Network Matching & Fee Extraction ──
        cex_fee_tokens = 0.0
        
        # If buying on CEX (min_exchange) and selling on DEX: we need WITHDRAWAL enabled on CEX for s.chain_id
        if not s.min_exchange.startswith("dex_"):
            status = await self.cex.get_deposit_withdraw_status(s.min_exchange, s.symbol)
            networks = status.get("networks", {})
            if networks:
                has_matching_network = False
                can_withdraw = True
                for net_id, net_info in networks.items():
                    if self.cex._resolve_chain(net_id) == s.chain_id:
                        has_matching_network = True
                        if net_info.get("withdraw") is False:
                            can_withdraw = False
                        else:
                            cex_fee_tokens = net_info.get("fee") or 0.0
                        break
                if not has_matching_network or not can_withdraw:
                    s_eff.effective_spread_pct = 0.0
                    s_eff.profit_usd = 0.0
                    return s_eff

        # If buying on DEX and selling on CEX (max_exchange): we need DEPOSIT enabled on CEX for s.chain_id
        if not s.max_exchange.startswith("dex_"):
            status = await self.cex.get_deposit_withdraw_status(s.max_exchange, s.symbol)
            networks = status.get("networks", {})
            if networks:
                has_matching_network = False
                can_deposit = True
                for net_id, net_info in networks.items():
                    if self.cex._resolve_chain(net_id) == s.chain_id:
                        has_matching_network = True
                        if net_info.get("deposit") is False:
                            can_deposit = False
                        break
                if not has_matching_network or not can_deposit:
                    s_eff.effective_spread_pct = 0.0
                    s_eff.profit_usd = 0.0
                    return s_eff

        # ── Step 1: Simulate Buy on min_exchange ──
        tokens_bought = None
        buy_levels = []
        if s.min_exchange.startswith("dex_"):
            liq = None
            price = None
            for p in s.all_prices:
                if p["exchange"] == s.min_exchange:
                    liq = p.get("liquidity_usd")
                    price = p.get("price_usd")
                    break
            if liq and price:
                tokens_bought = self.simulate_dex_buy(liq, price, trade_size_usd)
        else:
            ob = await self._get_orderbook_cached(s.min_exchange, s.symbol)
            if ob:
                tokens_bought, buy_levels = self.simulate_cex_buy(ob, trade_size_usd)

        if not tokens_bought or tokens_bought <= 0:
            s_eff.effective_spread_pct = 0.0
            s_eff.profit_usd = 0.0
            return s_eff

        s_eff.tokens_bought = tokens_bought
        s_eff.cex_fee_tokens = cex_fee_tokens
        
        # Deduct withdrawal fee
        tokens_to_sell = tokens_bought - cex_fee_tokens
        if tokens_to_sell <= 0:
            s_eff.effective_spread_pct = 0.0
            s_eff.profit_usd = 0.0
            s_eff.tokens_sold = 0.0
            return s_eff
            
        s_eff.tokens_sold = tokens_to_sell

        eff_buy_price = trade_size_usd / tokens_bought
        s_eff.effective_min_price = eff_buy_price

        # ── Step 2: Simulate Sell on max_exchange ──
        usd_received = None
        sell_levels = []
        if s.max_exchange.startswith("dex_"):
            liq = None
            price = None
            for p in s.all_prices:
                if p["exchange"] == s.max_exchange:
                    liq = p.get("liquidity_usd")
                    price = p.get("price_usd")
                    break
            if liq and price:
                usd_received = self.simulate_dex_sell(liq, price, tokens_to_sell)
        else:
            ob = await self._get_orderbook_cached(s.max_exchange, s.symbol)
            if ob:
                usd_received, sell_levels = self.simulate_cex_sell(ob, tokens_to_sell)

        if not usd_received or usd_received <= 0:
            s_eff.effective_spread_pct = 0.0
            s_eff.profit_usd = 0.0
            return s_eff

        eff_sell_price = usd_received / tokens_to_sell
        s_eff.effective_max_price = eff_sell_price

        eff_spread = ((eff_sell_price - eff_buy_price) / eff_buy_price) * 100
        s_eff.effective_spread_pct = round(eff_spread, 2)
        s_eff.profit_usd = round(usd_received - trade_size_usd, 2)
        
        s_eff.orderbook_levels_buy = buy_levels
        s_eff.orderbook_levels_sell = sell_levels

        return s_eff

    async def _get_cex_status_text(self, exchange_id: str, symbol: str, chain_id: str) -> str:
        if exchange_id.startswith("dex_"):
            return ""

        status = await self.cex.get_deposit_withdraw_status(exchange_id, symbol)

        net_name = None
        dep = None
        wd = None
        fee = None

        networks = status.get("networks", {})
        for net_id, net_info in networks.items():
            if self.cex._resolve_chain(net_id) == chain_id:
                net_name = net_id
                dep = net_info.get("deposit")
                wd = net_info.get("withdraw")
                fee = net_info.get("fee")
                break

        if dep is None and wd is None:
            dep = status.get("deposit")
            wd = status.get("withdraw")

        def status_emoji(val):
            if val is True:
                return "🟢 OK"
            if val is False:
                return t("🔴 Откл")
            return t("🟡 Нет данных")

        net_str = f" [{net_name}]" if net_name else ""
        fee_str = t(" | Комиссия вывода: {fee} {symbol}", fee=fee, symbol=symbol) if fee is not None else ""
        return t(
            "\n"
            "    └ 🏦 CEX{net_str}: Ввод: {dep} | Вывод: {wd}{fee_str}",
            net_str=net_str,
            dep=status_emoji(dep),
            wd=status_emoji(wd),
            fee_str=fee_str,
        )

    async def _format_alert(self, s: SpreadInfo) -> str:
        """Format a spread alert as an HTML Telegram message."""
        min_label = self._exchange_label(s.min_exchange)
        max_label = self._exchange_label(s.max_exchange)

        # Shorten contract address for display
        addr_short = (
            f"{s.contract_address[:6]}...{s.contract_address[-4:]}"
            if len(s.contract_address) > 12 else s.contract_address
        )

        min_pair_info = None
        max_pair_info = None
        for p in s.all_prices:
            if p["exchange"] == s.min_exchange:
                min_pair_info = p.get("pair_info")
            if p["exchange"] == s.max_exchange:
                max_pair_info = p.get("pair_info")

        min_url = get_trade_url(s.min_exchange, s.symbol, min_pair_info)
        max_url = get_trade_url(s.max_exchange, s.symbol, max_pair_info)

        min_status = await self._get_cex_status_text(s.min_exchange, s.symbol, s.chain_id)
        max_status = await self._get_cex_status_text(s.max_exchange, s.symbol, s.chain_id)

        min_price_str = f"${self._fmt_price(s.min_price)}"
        if s.effective_min_price:
            min_price_str += t(" (Ср: ${effective_min_price})", effective_min_price=self._fmt_price(s.effective_min_price))

        max_price_str = f"${self._fmt_price(s.max_price)}"
        if s.effective_max_price:
            max_price_str += t(" (Ср: ${effective_max_price})", effective_max_price=self._fmt_price(s.effective_max_price))

        spread_str = f"{s.spread_pct:.2f}%"
        if s.effective_spread_pct is not None:
            spread_str = t(
                "<b>{effective_spread_pct:.2f}%</b> (Сырой: {spread_pct:.2f}%)",
                effective_spread_pct=s.effective_spread_pct,
                spread_pct=s.spread_pct,
            )

        lines = [
            t("🚨 <b>Арбитраж: {symbol}</b>", symbol=s.symbol),
            f"{'📛 ' + s.name if s.name else ''}",
            f"🔗 {s.chain_id.upper()} | <code>{addr_short}</code>",
            "",
            t("💰 <b>Реальный спред: {spread_str}</b>", spread_str=spread_str),
        ]

        if s.trade_size_usd:
            profit_sign = "+" if s.profit_usd >= 0 else ""
            lines.append(t("💵 Объем сделки: <b>{trade_size_usd:.0f} USDT</b>", trade_size_usd=s.trade_size_usd))
            if s.tokens_bought:
                lines.append(t(
                    "📥 Будет куплено: <b>{tokens_bought:,.2f} {symbol}</b>",
                    tokens_bought=s.tokens_bought,
                    symbol=s.symbol,
                ))
            
            fee_val = s.cex_fee_tokens if s.cex_fee_tokens is not None else 0.0
            lines.append(t("⛽ Комиссия сети за перевод: <b>{fee_val:,.2f} {symbol}</b>", fee_val=fee_val, symbol=s.symbol))
            
            if s.tokens_sold:
                lines.append(t(
                    "📤 Чистыми на продажу: <b>{tokens_sold:,.2f} {symbol}</b>",
                    tokens_sold=s.tokens_sold,
                    symbol=s.symbol,
                ))
            lines.append(t(
                "📈 Ожидаемая прибыль: <b>{profit_sign}{profit_usd:.2f} USDT</b>",
                profit_sign=profit_sign,
                profit_usd=s.profit_usd,
            ))

        lines.extend([
            "",
            t(
                "📥 <b>Купить ({min_label}):</b> <a href='{min_url}'>Ссылка на покупку</a>",
                min_label=min_label,
                min_url=min_url,
            ),
            f"    └ {min_price_str}{min_status}",
            t(
                "📤 <b>Продать ({max_label}):</b> <a href='{max_url}'>Ссылка на продажу</a>",
                max_label=max_label,
                max_url=max_url,
            ),
            f"    └ {max_price_str}{max_status}",
            "",
        ])

        # Closed orderbook levels formatted as [1st order - last order]
        if s.orderbook_levels_buy:
            first_price = s.orderbook_levels_buy[0][0]
            last_price = s.orderbook_levels_buy[-1][0]
            if abs(first_price - last_price) < 1e-12:
                lines.append(t(
                    "📊 Диапазон ордеров покупки ({min_label}): <b>[${first_price}]</b>",
                    min_label=min_label,
                    first_price=self._fmt_price(first_price),
                ))
            else:
                lines.append(t(
                    "📊 Диапазон ордеров покупки ({min_label}): <b>[${first_price} - ${last_price}]</b>",
                    min_label=min_label,
                    first_price=self._fmt_price(first_price),
                    last_price=self._fmt_price(last_price),
                ))
            lines.append("")

        if s.orderbook_levels_sell:
            first_price = s.orderbook_levels_sell[0][0]
            last_price = s.orderbook_levels_sell[-1][0]
            if abs(first_price - last_price) < 1e-12:
                lines.append(t(
                    "📊 Диапазон ордеров продажи ({max_label}): <b>[${first_price}]</b>",
                    max_label=max_label,
                    first_price=self._fmt_price(first_price),
                ))
            else:
                lines.append(t(
                    "📊 Диапазон ордеров продажи ({max_label}): <b>[${first_price} - ${last_price}]</b>",
                    max_label=max_label,
                    first_price=self._fmt_price(first_price),
                    last_price=self._fmt_price(last_price),
                ))
            lines.append("")

        # All prices
        lines.append(t("📊 <b>Все сырые цены:</b>"))
        for p in sorted(s.all_prices, key=lambda x: x["price_usd"]):
            label = self._exchange_label(p["exchange"])
            tp = "DEX" if p["exchange"].startswith("dex_") else "CEX"
            extra = ""
            if p.get("liquidity_usd"):
                extra += t(" | Ликв: ${liquidity_usd:,.0f}", liquidity_usd=p['liquidity_usd'])
            if p.get("volume_24h"):
                extra += t(" | Объём: ${volume_24h:,.0f}", volume_24h=p['volume_24h'])
            lines.append(
                f"  • {label} ({tp}): ${self._fmt_price(p['price_usd'])}{extra}"
            )

        return "\n".join(lines)

    @staticmethod
    def _exchange_label(exchange: str) -> str:
        """Convert internal exchange name to readable label."""
        if exchange.startswith("dex_"):
            parts = exchange.split("_", 2)
            if len(parts) >= 3:
                return f"{parts[2].capitalize()} ({parts[1].upper()})"
            elif len(parts) == 2:
                return parts[1].upper()
        return exchange.upper()

    @staticmethod
    def _fmt_price(price: float) -> str:
        """Format price for display (smart decimal places)."""
        if price >= 1000:
            return f"{price:,.2f}"
        elif price >= 1:
            return f"{price:.4f}"
        elif price >= 0.001:
            return f"{price:.6f}"
        else:
            return f"{price:.10f}"

    async def get_top_spreads(self, telegram_id: int, trade_size_usd: float = 100.0, limit: int = 10) -> list[SpreadInfo]:
        """Get current top spreads from cache, or fallback to calculation if cache is cold."""
        now = time.time()

        # Check memory cache first
        cache_entry = self._cached_user_spreads.get(telegram_id)
        if cache_entry:
            cached_at, cached_size, cached_spreads = cache_entry
            # Cache is valid for 90 seconds and must match the current trade size
            if now - cached_at < 90 and abs(cached_size - trade_size_usd) < 0.01:
                return cached_spreads[:limit]

        # Cache miss / expired / settings changed: calculate on the fly (fast)
        coins_data = await models.get_all_coins_with_prices()
        raw_spreads: list[SpreadInfo] = []

        for coin_id, data in coins_data.items():
            if len(data["prices"]) < 2:
                continue

            spread = self._calculate_spread(
                coin_id, data["symbol"], data["name"],
                data.get("contract_address", ""),
                data.get("chain_id", ""),
                data["prices"], data["dex_pairs"],
            )
            if spread and spread.spread_pct > 0:
                raw_spreads.append(spread)

        # Sort raw spreads to get the best candidate coins first
        raw_spreads.sort(key=lambda s: s.spread_pct, reverse=True)

        # Take only the top 15 candidates to calculate effective spreads on cache miss
        candidates = raw_spreads[:15]
        spreads: list[SpreadInfo] = []

        for spread in candidates:
            spread_eff = await self._calculate_effective_spread(spread, trade_size_usd)
            if spread_eff and spread_eff.effective_spread_pct and spread_eff.effective_spread_pct > 0:
                spreads.append(spread_eff)

        # Sort by effective spread pct
        spreads.sort(key=lambda s: s.effective_spread_pct or 0, reverse=True)

        # Save to cache
        self._cached_user_spreads[telegram_id] = (now, trade_size_usd, spreads)
        return spreads[:limit]

    async def get_spread_for_coin(self, coin_id: int, trade_size_usd: float = 100.0) -> SpreadInfo | None:
        """Get spread calculation for a single coin by its database ID, adjusted for trade size."""
        data = await models.get_coin_with_prices(coin_id)
        if not data or len(data["prices"]) < 2:
            return None

        spread = self._calculate_spread(
            coin_id, data["symbol"], data["name"],
            data.get("contract_address", ""),
            data.get("chain_id", ""),
            data["prices"], data["dex_pairs"],
        )
        if not spread:
            return None

        return await self._calculate_effective_spread(spread, trade_size_usd)
