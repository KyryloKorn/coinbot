"""
Inline keyboards for the Telegram bot.
"""
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from i18n import t


def main_menu_kb() -> InlineKeyboardMarkup:
    """Main menu keyboard."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=t("📊 Текущие спреды"), callback_data="spreads"
            ),
        ],
        [
            InlineKeyboardButton(
                text=t("⚙️ Настройки"), callback_data="settings"
            ),
        ],
        [
            InlineKeyboardButton(
                text=t("🔔 Вкл/Выкл уведомления"), callback_data="toggle_alerts"
            ),
        ],
        [
            InlineKeyboardButton(
                text=t("ℹ️ Статус бота"), callback_data="status"
            ),
        ],
        [
            InlineKeyboardButton(
                text=t("🔄 Запустить сканирование"), callback_data="force_scan"
            ),
        ],
        [
            InlineKeyboardButton(
                text=t("🌐 English"), callback_data="toggle_lang"
            ),
        ],
    ])


def settings_main_kb() -> InlineKeyboardMarkup:
    """Main settings menu selection."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=t("📊 Изменить порог спреда"), callback_data="settings_spread"
            ),
        ],
        [
            InlineKeyboardButton(
                text=t("💵 Изменить объем сделки"), callback_data="settings_trade_size"
            ),
        ],
        [
            InlineKeyboardButton(
                text=t("◀️ Главное меню"), callback_data="back_to_menu"
            ),
        ],
    ])


def spread_select_kb() -> InlineKeyboardMarkup:
    """Quick spread threshold selection."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="1%", callback_data="set_spread_1"),
            InlineKeyboardButton(text="3%", callback_data="set_spread_3"),
            InlineKeyboardButton(text="5%", callback_data="set_spread_5"),
        ],
        [
            InlineKeyboardButton(text="10%", callback_data="set_spread_10"),
            InlineKeyboardButton(text="15%", callback_data="set_spread_15"),
            InlineKeyboardButton(text="20%", callback_data="set_spread_20"),
        ],
        [
            InlineKeyboardButton(
                text=t("✍️ Ввести вручную"), callback_data="set_spread_custom"
            ),
        ],
        [
            InlineKeyboardButton(
                text=t("◀️ Назад"), callback_data="settings"
            ),
        ],
    ])


def trade_size_select_kb() -> InlineKeyboardMarkup:
    """Quick trade size selection."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="50 USDT", callback_data="set_size_50"),
            InlineKeyboardButton(text="100 USDT", callback_data="set_size_100"),
            InlineKeyboardButton(text="200 USDT", callback_data="set_size_200"),
        ],
        [
            InlineKeyboardButton(text="500 USDT", callback_data="set_size_500"),
            InlineKeyboardButton(text="1000 USDT", callback_data="set_size_1000"),
        ],
        [
            InlineKeyboardButton(
                text=t("✍️ Ввести вручную"), callback_data="set_size_custom"
            ),
        ],
        [
            InlineKeyboardButton(
                text=t("◀️ Назад"), callback_data="settings"
            ),
        ],
    ])


def back_to_menu_kb() -> InlineKeyboardMarkup:
    """Simple back button."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=t("◀️ Главное меню"), callback_data="back_to_menu"
            ),
        ],
    ])


def spreads_list_kb(spreads: list, page: int = 1, total_pages: int = 1) -> InlineKeyboardMarkup:
    """Generate keyboard for spread list where each coin is a button with pagination."""
    buttons = []
    for s in spreads:
        chain = s.chain_id.upper() if hasattr(s, "chain_id") else ""
        label = f"{s.symbol} ({chain}) — {s.spread_pct:.2f}%"
        buttons.append([
            InlineKeyboardButton(
                text=label,
                callback_data=f"view_spread_{s.coin_id}"
            )
        ])
    
    # Pagination row
    if total_pages > 1:
        pag_row = []
        if page > 1:
            pag_row.append(
                InlineKeyboardButton(
                    text=t("◀️ Назад"),
                    callback_data=f"spreads_page_{page - 1}"
                )
            )
        # Display page indicator button (non-clickable placeholder)
        pag_row.append(
            InlineKeyboardButton(
                text=f"{page}/{total_pages}",
                callback_data="dummy"
            )
        )
        if page < total_pages:
            pag_row.append(
                InlineKeyboardButton(
                    text=t("Вперед ▶️"),
                    callback_data=f"spreads_page_{page + 1}"
                )
            )
        buttons.append(pag_row)
        
    # Back button
    buttons.append([
        InlineKeyboardButton(
            text=t("◀️ Главное меню"), callback_data="back_to_menu"
        )
    ])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def spread_detail_kb() -> InlineKeyboardMarkup:
    """Keyboard for detailed spread view."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=t("◀️ К списку спредов"), callback_data="spreads"
            ),
        ],
        [
            InlineKeyboardButton(
                text=t("🏠 Главное меню"), callback_data="back_to_menu"
            ),
        ]
    ])
