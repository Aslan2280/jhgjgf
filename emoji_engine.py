from __future__ import annotations

import inspect
import re
from functools import wraps
from typing import Any, Callable, Mapping, MutableMapping, Optional

from aiogram import BaseMiddleware, Bot
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

TG_EMOJIS: dict[str, tuple[str, str]] = {
    "fire": ("\U0001f525", "5368324170671202286"),
    "heart": ("\u2764\ufe0f", "5368324170671209999"),
}

_TG_EMOJI_RE = re.compile(
    r"<tg-emoji\b[^>]*>(.*?)</tg-emoji>",
    flags=re.IGNORECASE | re.DOTALL,
)

_BOT_METHODS_PATCHED = False
_BOT_CALL_PATCHED = False
_CALLBACK_ANSWER_PATCHED = False


class EmojiRegistry:
    def __init__(self, emoji_map: Mapping[str, tuple[str, str]]) -> None:
        self._map = emoji_map

    def __getattr__(self, name: str) -> str:
        emoji = self._map.get(name)
        if not emoji:
            return ""
        symbol, emoji_id = emoji
        return f'<tg-emoji emoji-id="{emoji_id}">{symbol}</tg-emoji>'


def strip_tg_emoji(text: str) -> str:
    if not text:
        return text
    return _TG_EMOJI_RE.sub(r"\1", text)


def sanitize_keyboard(markup: Any):
    if markup is None:
        return None

    if isinstance(markup, InlineKeyboardButton):
        _sanitize_button_like(markup)
        return markup

    if isinstance(markup, KeyboardButton):
        _sanitize_button_like(markup)
        return markup

    if isinstance(markup, InlineKeyboardMarkup):
        for row in markup.inline_keyboard:
            for button in row:
                _sanitize_button_like(button)
        return markup

    if isinstance(markup, ReplyKeyboardMarkup):
        for row in markup.keyboard:
            for button in row:
                _sanitize_button_like(button)
        return markup

    if isinstance(markup, InlineKeyboardBuilder):
        for button in list(markup.buttons):
            _sanitize_button_like(button)
        return markup

    if isinstance(markup, ReplyKeyboardBuilder):
        for button in list(markup.buttons):
            _sanitize_button_like(button)
        return markup

    if isinstance(markup, MutableMapping):
        _sanitize_mapping_markup(markup)
        return markup

    return markup


def _sanitize_button_like(button: Any) -> None:
    text = getattr(button, "text", None)
    if isinstance(text, str) and text:
        try:
            button.text = strip_tg_emoji(text)
        except Exception:
            pass


def _sanitize_mapping_markup(markup: MutableMapping[str, Any]) -> None:
    inline_rows = markup.get("inline_keyboard")
    if isinstance(inline_rows, list):
        for row in inline_rows:
            if not isinstance(row, list):
                continue
            for button in row:
                if isinstance(button, MutableMapping):
                    txt = button.get("text")
                    if isinstance(txt, str):
                        button["text"] = strip_tg_emoji(txt)

    reply_rows = markup.get("keyboard")
    if isinstance(reply_rows, list):
        for row in reply_rows:
            if not isinstance(row, list):
                continue
            for button in row:
                if isinstance(button, MutableMapping):
                    txt = button.get("text")
                    if isinstance(txt, str):
                        button["text"] = strip_tg_emoji(txt)


def _patch_bot_methods_for_reply_markup() -> None:
    global _BOT_METHODS_PATCHED
    if _BOT_METHODS_PATCHED:
        return

    for name in dir(Bot):
        if name.startswith("_"):
            continue

        func = getattr(Bot, name, None)
        if func is None or not callable(func):
            continue
        if getattr(func, "__keyboard_emoji_wrapped__", False):
            continue

        try:
            sig = inspect.signature(func)
        except Exception:
            continue
        if "reply_markup" not in sig.parameters:
            continue

        wrapped = _wrap_bot_method(func, sig)
        try:
            setattr(Bot, name, wrapped)
        except Exception:
            continue

    _BOT_METHODS_PATCHED = True


def _wrap_bot_method(
    method: Callable[..., Any], signature: inspect.Signature
) -> Callable[..., Any]:
    @wraps(method)
    async def wrapped(*args: Any, **kwargs: Any) -> Any:
        try:
            bound = signature.bind_partial(*args, **kwargs)
            if "reply_markup" in bound.arguments:
                bound.arguments["reply_markup"] = sanitize_keyboard(
                    bound.arguments.get("reply_markup")
                )
            return await method(*bound.args, **bound.kwargs)
        except Exception:
            if "reply_markup" in kwargs:
                kwargs["reply_markup"] = sanitize_keyboard(kwargs.get("reply_markup"))
            return await method(*args, **kwargs)

    setattr(wrapped, "__keyboard_emoji_wrapped__", True)
    return wrapped


def _patch_bot_call() -> None:
    global _BOT_CALL_PATCHED
    if _BOT_CALL_PATCHED:
        return

    original_call = getattr(Bot, "__call__", None)
    if original_call is None or not callable(original_call):
        return
    if getattr(original_call, "__keyboard_emoji_wrapped__", False):
        _BOT_CALL_PATCHED = True
        return

    @wraps(original_call)
    async def wrapped_call(self: Bot, method: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            if hasattr(method, "reply_markup"):
                method.reply_markup = sanitize_keyboard(
                    getattr(method, "reply_markup", None)
                )
        except Exception:
            pass

        if "reply_markup" in kwargs:
            kwargs["reply_markup"] = sanitize_keyboard(kwargs.get("reply_markup"))

        return await original_call(self, method, *args, **kwargs)

    setattr(wrapped_call, "__keyboard_emoji_wrapped__", True)
    setattr(Bot, "__call__", wrapped_call)
    _BOT_CALL_PATCHED = True


def _patch_callback_query_answer() -> None:
    global _CALLBACK_ANSWER_PATCHED
    if _CALLBACK_ANSWER_PATCHED:
        return

    original_answer = getattr(CallbackQuery, "answer", None)
    if original_answer is None or not callable(original_answer):
        return
    if getattr(original_answer, "__keyboard_emoji_wrapped__", False):
        _CALLBACK_ANSWER_PATCHED = True
        return

    @wraps(original_answer)
    async def wrapped_answer(self: CallbackQuery, *args: Any, **kwargs: Any) -> Any:
        new_args = args
        if args:
            args_list = list(args)
            if isinstance(args_list[0], str):
                args_list[0] = strip_tg_emoji(args_list[0])
            new_args = tuple(args_list)

        if "text" in kwargs and isinstance(kwargs.get("text"), str):
            kwargs["text"] = strip_tg_emoji(kwargs["text"])

        return await original_answer(self, *new_args, **kwargs)

    setattr(wrapped_answer, "__keyboard_emoji_wrapped__", True)
    setattr(CallbackQuery, "answer", wrapped_answer)
    _CALLBACK_ANSWER_PATCHED = True


class KeyboardEmojiMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        _patch_bot_call()
        _patch_bot_methods_for_reply_markup()
        _patch_callback_query_answer()

        if "reply_markup" in data:
            data["reply_markup"] = sanitize_keyboard(data.get("reply_markup"))

        result = await handler(event, data)

        if isinstance(result, dict) and "reply_markup" in result:
            result["reply_markup"] = sanitize_keyboard(result.get("reply_markup"))
            return result

        if hasattr(result, "reply_markup"):
            try:
                result.reply_markup = sanitize_keyboard(
                    getattr(result, "reply_markup", None)
                )
            except Exception:
                pass

        return result
