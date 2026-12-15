"""
Settings handler – spread threshold and trade size configuration.
Uses FSM for custom inputs.
"""
import logging

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from database import models
from keyboards.inline import (
    settings_main_kb,
    spread_select_kb,
    trade_size_select_kb,
    back_to_menu_kb,
)
from i18n import t

logger = logging.getLogger(__name__)
router = Router(name="settings")


class SettingsForm(StatesGroup):
    """FSM for custom inputs in settings."""
    waiting_for_spread = State()
    waiting_for_trade_size = State()


# ─── Show settings ─────────────────────────────────────────

@router.callback_query(F.data == "settings")
async def show_settings(callback: CallbackQuery) -> None:
    """Show current settings and settings menu."""
    user = await models.get_user(callback.from_user.id)
    current = user["min_spread_pct"] if user else 5.0
    trade_size = user["trade_size_usd"] if user else 100.0
    is_active = user["is_active"] if user else True

    status_emoji = "🟢" if is_active else "🔴"

    text = (
        t(
            "⚙️ <b>Настройки</b>\n\n"
            "📊 Порог спреда: <b>{current}%</b>\n"
            "💵 Объем сделки: <b>{trade_size:.0f} USDT</b>\n"
            "{status_emoji} Уведомления: <b>{v}</b>\n\n"
            "Выберите, что вы хотите настроить:",
            current=current,
            trade_size=trade_size,
            status_emoji=status_emoji,
            v=t('Включены') if is_active else t('Выключены'),
        )
    )
    await callback.message.edit_text(
        text, parse_mode="HTML", reply_markup=settings_main_kb()
    )
    await callback.answer()


# ─── Sub-menus ─────────────────────────────────────────────

@router.callback_query(F.data == "settings_spread")
async def settings_spread(callback: CallbackQuery) -> None:
    """Show spread threshold selection menu."""
    user = await models.get_user(callback.from_user.id)
    current = user["min_spread_pct"] if user else 5.0

    text = (
        t(
            "📊 <b>Настройка порога спреда</b>\n\n"
            "Текущий порог спреда: <b>{current}%</b>\n\n"
            "Выберите новый порог спреда или введите вручную:",
            current=current,
        )
    )
    await callback.message.edit_text(
        text, parse_mode="HTML", reply_markup=spread_select_kb()
    )
    await callback.answer()


@router.callback_query(F.data == "settings_trade_size")
async def settings_trade_size(callback: CallbackQuery) -> None:
    """Show trade size selection menu."""
    user = await models.get_user(callback.from_user.id)
    trade_size = user["trade_size_usd"] if user else 100.0

    text = (
        t(
            "💵 <b>Настройка объема сделки (USDT)</b>\n\n"
            "Мы используем этот объем для расчета спредов по стакану (CEX) и проскальзывания пула (DEX).\n\n"
            "Текущий объем сделки: <b>{trade_size:.0f} USDT</b>\n\n"
            "Выберите новый объем сделки или введите вручную:",
            trade_size=trade_size,
        )
    )
    await callback.message.edit_text(
        text, parse_mode="HTML", reply_markup=trade_size_select_kb()
    )
    await callback.answer()


# ─── Quick spread selection ────────────────────────────────

@router.callback_query(F.data.startswith("set_spread_"))
async def set_spread(callback: CallbackQuery, state: FSMContext) -> None:
    """Handle quick spread selection or custom input."""
    data = callback.data

    if data == "set_spread_custom":
        await callback.message.edit_text(
            t("✍️ Введите желаемый процент спреда (число от 0.1 до 100):"),
            parse_mode="HTML",
            reply_markup=back_to_menu_kb(),
        )
        await state.set_state(SettingsForm.waiting_for_spread)
        await callback.answer()
        return

    try:
        pct = float(data.replace("set_spread_", ""))
    except ValueError:
        await callback.answer(t("❌ Ошибка"), show_alert=True)
        return

    await models.update_user_spread(callback.from_user.id, pct)
    await callback.message.edit_text(
        t(
            "✅ Порог спреда установлен: <b>{pct}%</b>\n\n"
            "Вы будете получать уведомления, когда спред >= этого значения.",
            pct=pct,
        ),
        parse_mode="HTML",
        reply_markup=back_to_menu_kb(),
    )
    await callback.answer()
    logger.info("User %d set spread to %.1f%%", callback.from_user.id, pct)


# ─── Quick trade size selection ────────────────────────────

@router.callback_query(F.data.startswith("set_size_"))
async def set_trade_size(callback: CallbackQuery, state: FSMContext) -> None:
    """Handle quick trade size selection or custom input."""
    data = callback.data

    if data == "set_size_custom":
        await callback.message.edit_text(
            t("✍️ Введите желаемый объем сделки в USDT (число от 1 до 100000):"),
            parse_mode="HTML",
            reply_markup=back_to_menu_kb(),
        )
        await state.set_state(SettingsForm.waiting_for_trade_size)
        await callback.answer()
        return

    try:
        size = float(data.replace("set_size_", ""))
    except ValueError:
        await callback.answer(t("❌ Ошибка"), show_alert=True)
        return

    await models.update_user_trade_size(callback.from_user.id, size)
    await callback.message.edit_text(
        t(
            "✅ Объем сделки установлен: <b>{size:.0f} USDT</b>\n\n"
            "Спреды будут рассчитываться с учетом влияния этого объема на цену.",
            size=size,
        ),
        parse_mode="HTML",
        reply_markup=back_to_menu_kb(),
    )
    await callback.answer()
    logger.info("User %d set trade size to %.1f USDT", callback.from_user.id, size)


# ─── Custom input handlers (FSM) ───────────────────────────

@router.message(SettingsForm.waiting_for_spread)
async def process_custom_spread(message: Message, state: FSMContext) -> None:
    """Process user's custom spread input."""
    text = message.text.strip().replace(",", ".").replace("%", "")

    try:
        pct = float(text)
        if pct < 0.1 or pct > 100:
            raise ValueError("out of range")
    except (ValueError, TypeError):
        await message.answer(
            t(
                "❌ Введите число от 0.1 до 100.\n"
                "Пример: <b>3.5</b>",
            ),
            parse_mode="HTML",
        )
        return

    await models.update_user_spread(message.from_user.id, pct)
    await state.clear()
    await message.answer(
        t(
            "✅ Порог спреда установлен: <b>{pct}%</b>\n\n"
            "Вы будете получать уведомления, когда спред >= этого значения.",
            pct=pct,
        ),
        parse_mode="HTML",
        reply_markup=back_to_menu_kb(),
    )
    logger.info("User %d set custom spread to %.2f%%", message.from_user.id, pct)


@router.message(SettingsForm.waiting_for_trade_size)
async def process_custom_trade_size(message: Message, state: FSMContext) -> None:
    """Process user's custom trade size input."""
    text = message.text.strip().replace(",", ".").replace("$", "")

    try:
        size = float(text)
        if size < 1 or size > 100000:
            raise ValueError("out of range")
    except (ValueError, TypeError):
        await message.answer(
            t(
                "❌ Введите число от 1 до 100000.\n"
                "Пример: <b>150</b>",
            ),
            parse_mode="HTML",
        )
        return

    await models.update_user_trade_size(message.from_user.id, size)
    await state.clear()
    await message.answer(
        t(
            "✅ Объем сделки установлен: <b>{size:.0f} USDT</b>\n\n"
            "Спреды будут рассчитываться с учетом влияния этого объема на цену.",
            size=size,
        ),
        parse_mode="HTML",
        reply_markup=back_to_menu_kb(),
    )
    logger.info("User %d set custom trade size to %.1f USDT", message.from_user.id, size)
