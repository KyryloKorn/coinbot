"""
Interface language: Russian (source texts) or English (locales/en.py).

The language of the user being served lives in a context variable, so t()
needs no extra arguments. LanguageMiddleware sets it for every update.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator

from aiogram import BaseMiddleware

from database import models
from locales.en import EN

DEFAULT_LANG = "ru"

_lang: ContextVar[str] = ContextVar("lang", default=DEFAULT_LANG)


def get_lang() -> str:
    return _lang.get()


def set_lang(lang: str | None) -> None:
    _lang.set("en" if lang == "en" else DEFAULT_LANG)


@contextmanager
def use_lang(lang: str | None) -> Iterator[None]:
    """Temporarily switch the language, e.g. to message another user."""
    token = _lang.set("en" if lang == "en" else DEFAULT_LANG)
    try:
        yield
    finally:
        _lang.reset(token)


def t(text: str, /, **values: Any) -> str:
    """Translate a source text and fill in its {placeholders}."""
    if _lang.get() == "en":
        text = EN.get(text, text)
    return text.format(**values) if values else text


class LanguageMiddleware(BaseMiddleware):
    """Load the language of the user who sent the update."""

    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        row = await models.get_user(user.id) if user else None
        set_lang(row.get("lang") if row else None)
        return await handler(event, data)
