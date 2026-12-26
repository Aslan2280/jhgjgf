import json
import math
import random
import re
import sqlite3
import time
from functools import wraps
from typing import Any

from aiogram import BaseMiddleware, types

import app_context
from emoji_engine import KeyboardEmojiMiddleware

MAINTENANCE_STATE_FILE = app_context.MAINTENANCE_STATE_FILE
SPECIAL_ADMINS = app_context.SPECIAL_ADMINS
DB_PATH = app_context.DB_PATH
E = app_context.E


def _load_maintenance_state() -> dict:
    state = {"enabled": False, "updated_at": 0}
    if not MAINTENANCE_STATE_FILE.exists():
        return state
    try:
        raw = json.loads(MAINTENANCE_STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return state
    if isinstance(raw, dict):
        state["enabled"] = bool(raw.get("enabled"))
        try:
            state["updated_at"] = int(raw.get("updated_at") or 0)
        except Exception:
            state["updated_at"] = 0
    return state


def _save_maintenance_state(enabled: bool) -> dict:
    state = {
        "enabled": bool(enabled),
        "updated_at": int(time.time()),
    }
    MAINTENANCE_STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return state


def gadmins():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT user_id FROM admins")
    admins = [row[0] for row in cursor.fetchall()]

    conn.close()
    return admins


_last_action_time = {}


_last_action_time = getattr(globals(), "_last_action_time", {})
_telegram_retry_until = getattr(globals(), "_telegram_retry_until", {})


def flood_protect(min_delay: float = 0.5):
    try:
        from aiogram.utils.exceptions import RetryAfter
    except Exception:
        RetryAfter = None

    def decorator(handler):
        @wraps(handler)
        async def wrapper(callback, *args, **kwargs):
            now = time.time()

            user_id = None
            try:
                user_id = str(callback.from_user.id)
            except Exception:
                user_id = "unknown"
            try:
                if callback.from_user and callback.from_user.id in SPECIAL_ADMINS:
                    return await handler(callback, *args, **kwargs)
            except Exception:
                pass

            last = _last_action_time.get(user_id, 0)
            if now - last < min_delay:
                texts = [
                    f"{E.waiting} Подожди немного...",
                    f"{E.waiting} Да куда ты спешиш?",
                    f"{E.waiting} Ща сек, обработка...",
                    f"{E.waiting} Ну погоди же ты...",
                    f"{E.waiting} Не спеши...",
                    f"{E.waiting} Загружаюсь...",
                    f"{E.waiting} Да погоди йомайо...",
                    f"{E.waiting} Хочешь ошибку чтоли?",
                    f"{E.waiting} Помедленней...",
                ]
                try:
                    return await callback.answer(
                        f"{random.choice(texts)}", show_alert=False
                    )
                except Exception:
                    return None

            _last_action_time[user_id] = now

            chat_id = None
            try:
                chat_id = callback.message.chat.id
            except Exception:
                try:
                    chat_id = callback.message.chat.get("id")  # на випадок словника
                except Exception:
                    chat_id = getattr(callback.from_user, "id", None)

            # Перевірка чи вже відомий retry until для цього чату
            if chat_id is not None:
                retry_until = _telegram_retry_until.get(chat_id)
                if retry_until and now < retry_until:
                    remaining = int(retry_until - now)
                    try:
                        await callback.answer(
                            f"Ждите, лимит телеграм ({remaining} сек)", show_alert=False
                        )
                    except Exception:
                        pass
                    return None

            try:
                return await handler(callback, *args, **kwargs)

            except Exception as e:
                # Якщо aiogram дає спеціальний виняток RetryAfter
                if RetryAfter is not None and isinstance(e, RetryAfter):
                    secs = int(getattr(e, "timeout", 0) or 0)
                    if chat_id is not None and secs > 0:
                        _telegram_retry_until[chat_id] = time.time() + secs
                    try:
                        await callback.answer(
                            f"Ждите, лимит телеграм. Повтор через {secs} сек.",
                            show_alert=False,
                        )
                    except Exception:
                        pass
                    return None

                # Перетворюємо на нижній регістр для пошуку ключових фраз
                msg = str(e).lower()

                # Спроба витягнути "retry after N" з тексту помилки
                # формати: "retry after 32", "retry_after=32", "retry after: 32"
                m = re.search(r"retry[_\s-]*after[:=\s]*([0-9]+)", msg)
                secs = None
                if m:
                    try:
                        secs = int(m.group(1))
                    except Exception:
                        secs = None

                # інший варіант: "retry_after=32"
                if secs is None:
                    m2 = re.search(r"retry_after[:=\s]*([0-9]+)", msg)
                    if m2:
                        try:
                            secs = int(m2.group(1))
                        except Exception:
                            secs = None

                if secs:
                    if chat_id is not None:
                        _telegram_retry_until[chat_id] = time.time() + secs
                    try:
                        # Це повідомлення було в завданні — саме так буде писати
                        await callback.answer(
                            f"Ждите, лимит телеграм. Повтор через {secs} сек.",
                            show_alert=False,
                        )
                    except Exception:
                        pass
                    return None

                # Ключові слова/фрази, які вказують на помилку редагування через спам/ліміти/неможливість редагувати
                spam_or_edit_errors = (
                    "spam",
                    "slow_down",
                    "too many requests",
                    "message to edit not found",
                    "message is not modified",
                    "can't edit message",
                    "can't delete message",
                    "cant edit",
                    "edit_message",
                    "edit_text",
                    "message can't be edited",
                    "editmessagetext",
                    "flood",
                )

                if any(k in msg for k in spam_or_edit_errors):
                    try:
                        await callback.answer(
                            f"Ждите, лимит телеграм", show_alert=False
                        )
                    except Exception:
                        pass
                    return None

                # Якщо не підпадає під відомі помилки — підняти далі
                raise

        return wrapper

    return decorator


_message_rate_windows = getattr(globals(), "_message_rate_windows", {})
_message_rate_last_warn = getattr(globals(), "_message_rate_last_warn", {})
_message_rate_retry_until = getattr(globals(), "_message_rate_retry_until", {})


class MessageRateLimitMiddleware(BaseMiddleware):
    def __init__(
        self,
        max_messages: int = 4,
        window_seconds: float = 5.0,
        warn_cooldown: float = 1.0,
    ) -> None:
        self.max_messages = max_messages
        self.window_seconds = window_seconds
        self.warn_cooldown = warn_cooldown

    async def __call__(self, handler, event: types.Message, data):
        text = ""
        try:
            text = str(event.text or "").strip()
        except Exception:
            text = ""
        is_command = text.startswith("/")
        if not is_command:
            return await handler(event, data)

        try:
            if (
                app_context.TECH_TIMEOUT
                and event.from_user
                and event.from_user.id not in SPECIAL_ADMINS
            ):
                return await handler(event, data)
        except Exception:
            pass
        try:
            if event.from_user and event.from_user.id in SPECIAL_ADMINS:
                return await handler(event, data)
        except Exception:
            pass

        chat_id = None
        try:
            chat_id = event.chat.id
        except Exception:
            chat_id = getattr(event.from_user, "id", None)

        if chat_id is None:
            return await handler(event, data)

        now = time.time()
        retry_until = _message_rate_retry_until.get(chat_id)
        if retry_until and now < retry_until:
            return None

        timestamps = _message_rate_windows.get(chat_id, [])
        timestamps = [t for t in timestamps if now - t <= self.window_seconds]

        if len(timestamps) >= self.max_messages:
            remaining = int(math.ceil(self.window_seconds - (now - timestamps[0])))
            if remaining < 1:
                remaining = 1
            _message_rate_retry_until[chat_id] = now + remaining
            last_warn = _message_rate_last_warn.get(chat_id, 0)
            if now - last_warn >= self.warn_cooldown:
                _message_rate_last_warn[chat_id] = now
                try:
                    await event.answer(
                        f"⚠️ <b>Достигнут лимит по сообщениям.</b>\n{gline()}\n"
                        f"{E.waiting} Ждите {remaining} секунд перед следующим сообщением"
                    )
                except Exception:
                    pass
            _message_rate_windows[chat_id] = timestamps
            return None

        timestamps.append(now)
        _message_rate_windows[chat_id] = timestamps
        return await handler(event, data)


class TechTimeoutMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        try:
            user_id = event.from_user.id
        except Exception:
            user_id = None

        if not app_context.TECH_TIMEOUT or (user_id in SPECIAL_ADMINS):
            return await handler(event, data)

        try:
            if isinstance(event, types.CallbackQuery):
                await event.answer(
                    f"{E.waiting} <b>Ведутся технические работы, ожидайте</b>",
                    show_alert=False,
                )
            elif isinstance(event, types.Message):
                await event.answer(
                    f"{E.waiting} <b>Ведутся технические работы, ожидайте</b>"
                )
        except Exception:
            pass
        return None


def setup_middlewares(dp):
    dp.update.outer_middleware(KeyboardEmojiMiddleware())
    dp.message.outer_middleware(TechTimeoutMiddleware())
    dp.message.outer_middleware(MessageRateLimitMiddleware())
    dp.callback_query.outer_middleware(TechTimeoutMiddleware())
