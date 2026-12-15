"""
Alerts handler – view current spreads, toggle notifications,
trigger scans, and view bot status.
"""
import asyncio
import logging

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from aiogram.exceptions import TelegramBadRequest

from database import models
from keyboards.inline import back_to_menu_kb, main_menu_kb, spreads_list_kb, spread_detail_kb
from i18n import t

logger = logging.getLogger(__name__)
router = Router(name="alerts")


# ─── Toggle alerts ─────────────────────────────────────────

@router.callback_query(F.data == "toggle_alerts")
async def toggle_alerts(callback: CallbackQuery) -> None:
    """Toggle alert notifications on/off."""
    new_state = await models.toggle_user_active(callback.from_user.id)

    if new_state is None:
        await callback.answer(t("❌ Сначала нажмите /start"), show_alert=True)
        return

    emoji = "🟢" if new_state else "🔴"
    state_text = t("включены") if new_state else t("выключены")

    await callback.message.edit_text(
        t("{emoji} Уведомления <b>{state_text}</b>", emoji=emoji, state_text=state_text),
        parse_mode="HTML",
        reply_markup=back_to_menu_kb(),
    )
    await callback.answer()
    logger.info("User %d toggled alerts to %s", callback.from_user.id, new_state)


# ─── View current spreads ─────────────────────────────────

@router.callback_query(F.data == "spreads")
@router.callback_query(F.data.startswith("spreads_page_"))
async def show_spreads(callback: CallbackQuery) -> None:
    """Show current price spreads with pagination."""
    # Determine the page to display
    page = 1
    if callback.data.startswith("spreads_page_"):
        try:
            page = int(callback.data.replace("spreads_page_", ""))
        except ValueError:
            page = 1

    # Import here to avoid circular import; price_monitor is set in bot.py
    from bot import price_monitor

    await callback.answer(t("⏳ Загрузка..."))

    user = await models.get_user(callback.from_user.id)
    trade_size_usd = user.get("trade_size_usd") if user else 100.0

    # Load up to 100 spreads for pagination
    spreads = await price_monitor.get_top_spreads(
        telegram_id=callback.from_user.id,
        trade_size_usd=trade_size_usd,
        limit=100,
    )

    if not spreads:
        await callback.message.edit_text(
            t(
                "📊 <b>Текущие спреды</b>\n\n"
                "Данных пока нет. Дождитесь первого сканирования и проверки цен.",
            ),
            parse_mode="HTML",
            reply_markup=back_to_menu_kb(),
        )
        return

    # Calculate pagination slices
    items_per_page = 10
    total_pages = (len(spreads) + items_per_page - 1) // items_per_page
    
    if page < 1:
        page = 1
    if page > total_pages:
        page = total_pages

    start_idx = (page - 1) * items_per_page
    end_idx = start_idx + items_per_page
    page_spreads = spreads[start_idx:end_idx]

    text = (
        t(
            "📊 <b>Текущие спреды (Страница {page}/{total_pages})</b>\n\n"
            "Всего найдено спредов: <b>{n_spreads}</b>.\n"
            "Выберите монету для просмотра деталей:",
            page=page,
            total_pages=total_pages,
            n_spreads=len(spreads),
        )
    )
    try:
        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=spreads_list_kb(page_spreads, page=page, total_pages=total_pages),
        )
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            raise


@router.callback_query(F.data == "dummy")
async def dummy_callback(callback: CallbackQuery) -> None:
    """Ignore dummy clicks on page indicator."""
    await callback.answer()


@router.callback_query(F.data.startswith("view_spread_"))
async def view_detail_spread(callback: CallbackQuery) -> None:
    """Show detailed spread info with trade links."""
    from bot import price_monitor

    coin_id_str = callback.data.replace("view_spread_", "")
    try:
        coin_id = int(coin_id_str)
    except ValueError:
        await callback.answer(t("❌ Неверный ID монеты"), show_alert=True)
        return

    await callback.answer(t("⏳ Загрузка деталей..."))

    user = await models.get_user(callback.from_user.id)
    trade_size_usd = user.get("trade_size_usd") if user else 100.0

    spread = await price_monitor.get_spread_for_coin(coin_id, trade_size_usd=trade_size_usd)

    if not spread:
        await callback.message.edit_text(
            t(
                "❌ <b>Детали спреда недоступны</b>\n\n"
                "Возможно, данные устарели или цены больше недоступны.",
            ),
            parse_mode="HTML",
            reply_markup=spread_detail_kb(),
        )
        return

    msg = await price_monitor._format_alert(spread)

    try:
        await callback.message.edit_text(
            msg,
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=spread_detail_kb(),
        )
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            raise


# ─── Bot status ────────────────────────────────────────────

@router.callback_query(F.data == "status")
async def show_status(callback: CallbackQuery) -> None:
    """Show bot status: tracked coins, user settings, etc."""
    from bot import scanner

    coin_count = await models.get_coin_count()
    user = await models.get_user(callback.from_user.id)

    spread_pct = user["min_spread_pct"] if user else "—"
    trade_size = user["trade_size_usd"] if user else 100.0
    is_active = user["is_active"] if user else False
    status_emoji = "🟢" if is_active else "🔴"
    scan_status = t("🔄 Идёт сканирование...") if scanner.is_scanning else t("✅ Ожидание")

    text = (
        t(
            "ℹ️ <b>Статус бота</b>\n\n"
            "🪙 Отслеживаемых монет: <b>{coin_count}</b>\n"
            "📊 Ваш порог спреда: <b>{spread_pct}%</b>\n"
            "💵 Объем сделки: <b>{trade_size:.0f} USDT</b>\n"
            "{status_emoji} Уведомления: <b>{v}</b>\n"
            "🔍 Сканер: {scan_status}\n\n"
            "<b>CEX:</b> Binance, Bybit, Gate, Bitget, MEXC\n"
            "<b>DEX:</b> Ethereum, BSC, Arbitrum, Polygon, Solana, Base, Optimism, Avalanche, Tron",
            coin_count=coin_count,
            spread_pct=spread_pct,
            trade_size=trade_size,
            status_emoji=status_emoji,
            v=t('Вкл') if is_active else t('Выкл'),
            scan_status=scan_status,
        )
    )
    await callback.message.edit_text(
        text, parse_mode="HTML", reply_markup=back_to_menu_kb()
    )
    await callback.answer()


# ─── Force scan ────────────────────────────────────────────

@router.callback_query(F.data == "force_scan")
async def force_scan(callback: CallbackQuery) -> None:
    """Trigger a manual scan."""
    from bot import scanner, run_scan

    if scanner.is_scanning:
        await callback.answer(
            t("⏳ Сканирование уже выполняется"), show_alert=True
        )
        return

    await callback.answer(t("🔄 Запускаю сканирование..."))
    await callback.message.edit_text(
        t(
            "🔄 <b>Сканирование запущено...</b>\n\n"
            "Это может занять несколько минут.\n"
            "Вы получите уведомление по завершении.",
        ),
        parse_mode="HTML",
        reply_markup=back_to_menu_kb(),
    )

    # Run scan in background
    asyncio.create_task(_do_scan(callback.from_user.id, callback.message))


async def _do_scan(user_id: int, message) -> None:
    """Background scan task."""
    from bot import scanner

    try:
        stats = await scanner.scan_and_match()
        text = (
            t(
                "✅ <b>Сканирование завершено!</b>\n\n"
                "🔍 Проверено символов CEX: <b>{total_cex_symbols}</b>\n"
                "✅ Найдено совпадений: <b>{matched}</b>\n"
                "⏭ Пропущено: <b>{skipped}</b>\n"
                "❌ Ошибок: <b>{errors}</b>",
                total_cex_symbols=stats['total_cex_symbols'],
                matched=stats['matched'],
                skipped=stats['skipped'],
                errors=stats.get('errors', 0),
            )
        )
    except Exception as exc:
        text = t(
            "❌ <b>Ошибка сканирования:</b>\n"
            "{exc}",
            exc=exc,
        )
        logger.error("Scan error: %s", exc, exc_info=True)

    try:
        await message.edit_text(
            text, parse_mode="HTML", reply_markup=main_menu_kb()
        )
    except Exception:
        pass


# ─── /spreads command (text shortcut) ─────────────────────

@router.message(Command("spreads"))
async def cmd_spreads(message: Message) -> None:
    """Show top spreads via text command."""
    from bot import price_monitor

    user = await models.get_user(message.from_user.id)
    trade_size_usd = user.get("trade_size_usd") if user else 100.0

    spreads = await price_monitor.get_top_spreads(
        telegram_id=message.from_user.id,
        trade_size_usd=trade_size_usd,
        limit=10,
    )

    if not spreads:
        await message.answer(
            t("📊 Данных о спредах пока нет. Дождитесь сканирования."),
            parse_mode="HTML",
        )
        return

    await message.answer(
        t(
            "📊 <b>Текущие спреды (Топ-10)</b>\n\n"
            "Выберите монету для просмотра деталей:",
        ),
        parse_mode="HTML",
        reply_markup=spreads_list_kb(spreads),
    )


# ─── Helpers ───────────────────────────────────────────────

def _exchange_label(exchange: str) -> str:
    if exchange.startswith("dex_"):
        parts = exchange.split("_", 2)
        if len(parts) >= 3:
            return f"{parts[2].capitalize()} ({parts[1].upper()})"
        elif len(parts) == 2:
            return parts[1].upper()
    return exchange.capitalize()


def _fmt_price(price: float) -> str:
    if price >= 1000:
        return f"{price:,.2f}"
    elif price >= 1:
        return f"{price:.4f}"
    elif price >= 0.001:
        return f"{price:.6f}"
    else:
        return f"{price:.10f}"
