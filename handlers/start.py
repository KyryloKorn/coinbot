"""
/start handler and main menu navigation.
"""
import logging

from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery

from database import models
from i18n import get_lang, set_lang, t
from keyboards.inline import main_menu_kb

logger = logging.getLogger(__name__)
router = Router(name="start")

WELCOME_TEXT = (
    "👋 <b>Добро пожаловать в CoinBot!</b>\n\n"
    "Я отслеживаю цены криптовалют на CEX и DEX биржах "
    "и уведомляю вас об арбитражных возможностях.\n\n"
    "<b>Поддерживаемые CEX:</b> Binance, Bybit, Gate, Bitget, MEXC\n"
    "<b>Поддерживаемые DEX сети:</b> Ethereum, BSC, Arbitrum, Polygon, Solana, Base, Optimism, Avalanche, Tron\n\n"
    "Выберите действие:"
)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    """Register user and show main menu."""
    await models.upsert_user(message.from_user.id)
    await message.answer(
        t(WELCOME_TEXT),
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )
    logger.info("User %d started the bot", message.from_user.id)


@router.callback_query(F.data == "back_to_menu")
async def back_to_menu(callback: CallbackQuery) -> None:
    """Return to main menu."""
    await callback.message.edit_text(
        t(WELCOME_TEXT),
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "toggle_lang")
async def toggle_lang(callback: CallbackQuery) -> None:
    """Switch the interface between Russian and English."""
    lang = "ru" if get_lang() == "en" else "en"
    await models.upsert_user(callback.from_user.id)
    await models.update_user_lang(callback.from_user.id, lang)
    set_lang(lang)
    await callback.message.edit_text(
        t(WELCOME_TEXT),
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )
    await callback.answer()
