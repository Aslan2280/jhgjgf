import asyncio
import json
import math
import random
import re
import secrets
import sqlite3
import string
import tempfile
import time
import traceback
import zipfile
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from html import escape
from io import BytesIO, StringIO
from os import path
from pathlib import Path
from typing import Any

import requests
from aiogram import BaseMiddleware, F, html, types
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from captcha.image import ImageCaptcha

import app_context
from config import CRYPTOPAY_API_TOKEN, STATUSES
from funcs import _save_maintenance_state

DB_PATH = app_context.DB_PATH
E = app_context.E
SPECIAL_ADMINS = app_context.SPECIAL_ADMINS
bot = app_context.bot
REFERRAL_REWARD = 5000
BOT_USERNAME = "griskbot"
LOG_PATH = Path("logs/app.log")
LOGS_PER_PAGE = 10
CHECK_UNLOCK_PRICE = 100000
CHECK_CODE_LENGTH = 10
CHECK_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
TOP_CACHE = {"time": 0.0, "text": ""}
TOP_CHAT_CACHE = {}
TOP_CACHE_TTL = 15
TOP_CHAT_CACHE_TTL = 60
TOP_CHAT_SCAN_LIMIT = 200
LOTTERY_CACHE = {}
LOTTERY_COOLDOWN = timedelta(hours=6)
LOTTERY_PRIZE = 1000
TOWER_ROWS = 9
TOWER_LOCKS = {}
GOLD_MULTIPLIERS = [2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096]
GOLD_LOCKS = {}
DIAMOND_GAMES = {}
DIAMOND_LOCKS = {}
DIAMOND_ROWS = 16
DIAMOND_COLUMNS = 3
DIAMOND_SHOW_PREV_ROWS = 6
DIAMOND_FINAL_VISIBLE_ROWS = 8
DIAMOND_HOUSE_EDGE = 0.985
MINES_GAMES = {}
MINES_LOCKS = {}
FOOTBALL_MULTIPLIERS = {"gol": 1.6, "mimo": 2.2}
ACTIVE_FOOTBALL_GAMES = {}
ACTIVE_COIN_GAMES = {}
ACTIVE_DARTS_GAMES = {}
OCHKO_GAMES = {}
OCHKO_LOCKS = {}
CRYPTOPAY_API_URL = "https://pay.crypt.bot/api"
DONATE_USD_PER_XPOT = Decimal("0.02")
DONATE_XPOTS_PER_USD = 50
DONATE_MULTIPLIER_KEY = "__donate_multiplier__"
UNBAN_USD_PRICE = Decimal("1.5")
CAPTCHA_SETTINGS_KEY = "__captcha_settings__"
ADMIN_DAILY_LIMITS_KEY = "__admin_daily_limits__"
CAPTCHA_PENDING = {}
CAPTCHA_WINDOW_SECONDS = 60
CAPTCHA_TRIGGER_COUNT = 50
CAPTCHA_CODE_LENGTH = 5
BROKER_BASE_BUY_RATE = 4000
BROKER_BASE_SELL_RATE = 3000
EXCHANGE_RATE_HINT = 3500
BROKER_MIN_BUY_RATE = 3200
BROKER_MAX_BUY_RATE = 5200
BROKER_MIN_SELL_RATE = 2200
BROKER_MAX_SELL_RATE = 3900
BROKER_RATE_ROUND_STEP = 10
BROKER_RATE_CACHE_TTL = 20.0
BROKER_RATE_CACHE = {"ts": 0.0, "data": None}
GAME_INACTIVITY_TIMEOUT = 24 * 60 * 60
GAME_HISTORY_PAGE_SIZE = 5
GAME_SEPARATOR = "<code>• • • • • • • • • • • • •</code>"
ADMIN_DB_LOCK = asyncio.Lock()
ADMIN_PENDING_ACTIONS = {}
ADMIN_SETUP_SESSIONS = {}
EXCHANGE_PENDING_ACTIONS = {}
MESSAGE_RATE_WINDOWS = {}
MESSAGE_RATE_LAST_WARN = {}
MESSAGE_RATE_RETRY_UNTIL = {}
CALLBACK_LAST_ACTION_TIME = {}
CALLBACK_RETRY_UNTIL = {}
BAN_REPLY_COOLDOWN = {}
ADMIN_DEFAULT_PERMISSIONS = {
    "panel": True,
    "get": True,
    "grant_rbits": True,
    "grant_xpots": True,
    "ban": True,
    "unban": True,
    "gdata": True,
    "restore": True,
}
ADMIN_LIMIT_PRESETS = {
    "grant_rbits": [
        None,
        10000,
        50000,
        100000,
        500000,
        1000000,
        5000000,
        10000000,
        100000000,
    ],
    "grant_xpots": [None, 50, 100, 250, 500, 1000, 5000],
}
GDATA_SKIP_NAMES = {"old.py", "risk.zip"}
GDATA_SKIP_DIRS = {"__pycache__", ".git", ".idea", ".venv", "venv"}
GAME_TITLES = {
    "tower": f"{E.tower} Башня",
    "gold": f"{E.money} Золото",
    "cube": f"{E.dice} Кубик",
    "diamond": f"{E.diamonds} Алмазы",
    "mines": f"{E.bomb} Мины",
    "crash": f"{E.lightning} Краш",
    "risk": f"{E.dice} Риск",
    "football": f"{E.darts} Футбол",
    "ochko": f"{E.card} Очко",
}
GAME_RESULT_TEXT = {
    "won": f"{E.check_mark} Игра выиграна.",
    "collected": f"{E.money} Выигрыш забран.",
    "lost": f"{E.no} Игра проиграна.",
    "cancelled": f"{E.stop2} Игра отменена.",
}


def gline() -> str:
    row = "• " * 13
    return "<code>" + row + "</code>"


def build_ban_text(user_id: int) -> str:
    row = get_ban_row(int(user_id))
    if not row:
        return f"{E.stop} <b>Ты забанен.</b>"
    reason = str(row["reason"] or "не указана")
    remaining = format_remaining(int(row["created_at"] or 0), row["duration"])
    return (
        f"{E.stop} <b>Ты забанен.</b>\n{gline()}\n"
        f"{E.waiting} <b>Срок:</b> {remaining}\n"
        f"{E.info} <b>Причина:</b> {html.quote(reason)}\n"
    )


def build_ban_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.bill} Купить разбан за $1.5",
                    url=f"https://t.me/{BOT_USERNAME}?start=buy_unban",
                )
            ]
        ]
    )


def ensure_log_file(log_path: Path = LOG_PATH) -> Path:
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if not log_path.exists():
        log_path.write_text("", encoding="utf-8")
    return log_path


def clear_app_logs(log_path: Path = LOG_PATH):
    log_path = ensure_log_file(log_path)
    log_path.write_text("", encoding="utf-8")


def append_app_log(
    kind: str,
    user_id: int | str | None = None,
    text: str | None = None,
    username: str | None = None,
    chat_id: int | str | None = None,
    extra: dict | None = None,
):
    entry = {
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "kind": str(kind or "info"),
        "user_id": None if user_id is None else str(user_id),
        "username": str(username or ""),
        "chat_id": None if chat_id is None else str(chat_id),
        "text": str(text or ""),
        "extra": extra or {},
    }
    log_path = ensure_log_file()
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def load_app_logs(kind_filter: str = "all") -> list[dict]:
    log_path = ensure_log_file()
    entries = []
    with log_path.open("r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except Exception:
                continue
            if not isinstance(item, dict):
                continue
            item_kind = str(item.get("kind") or "")
            if kind_filter != "all" and item_kind != kind_filter:
                continue
            entries.append(item)
    return list(reversed(entries))


def build_logs_keyboard(owner_id: int, kind_filter: str, page: int, total_pages: int):
    prev_page = max(0, page - 1)
    next_page = min(total_pages - 1, page + 1)
    rows = [
        [
            InlineKeyboardButton(
                text="Все", callback_data=f"admin_logs:{owner_id}:all:0"
            ),
            InlineKeyboardButton(
                text="Админ", callback_data=f"admin_logs:{owner_id}:admin:0"
            ),
            InlineKeyboardButton(
                text="Передачи", callback_data=f"admin_logs:{owner_id}:transfer:0"
            ),
        ],
        [
            InlineKeyboardButton(
                text="Начисления", callback_data=f"admin_logs:{owner_id}:accrual:0"
            ),
            InlineKeyboardButton(
                text="Назад", callback_data=f"admin_action:{owner_id}:home"
            ),
        ],
    ]
    if owner_id == app_context.THE_OWNER:
        rows.append(
            [
                InlineKeyboardButton(
                    text="Очистить логи",
                    callback_data=f"admin_logs_clear:{owner_id}:{kind_filter}:{page}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="⬅️",
                callback_data=f"admin_logs:{owner_id}:{kind_filter}:{prev_page}",
            ),
            InlineKeyboardButton(
                text=f"{page + 1}/{total_pages}",
                callback_data=f"admin_logs:{owner_id}:noop:{page}",
            ),
            InlineKeyboardButton(
                text="➡️",
                callback_data=f"admin_logs:{owner_id}:{kind_filter}:{next_page}",
            ),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def render_logs_page(
    entries: list[dict], kind_filter: str, page: int
) -> tuple[str, int]:
    total_pages = max(1, math.ceil(len(entries) / LOGS_PER_PAGE))
    page = max(0, min(page, total_pages - 1))
    start = page * LOGS_PER_PAGE
    chunk = entries[start : start + LOGS_PER_PAGE]
    title_map = {
        "all": "Все логи",
        "admin": "Админ действия",
        "transfer": "Передачи",
        "accrual": "Начисления",
    }
    lines = [
        f"{E.todo} <b>{title_map.get(kind_filter, 'Логи')}</b>",
        gline(),
    ]
    if not chunk:
        lines.append(f"{E.info} Логи пусты.")
    else:
        for item in chunk:
            username = (
                f"@{item['username']}" if item.get("username") else "без username"
            )
            user_id = item.get("user_id") or "?"
            lines.append(
                f"<b>{html.quote(str(item.get('ts') or ''))}</b>\n"
                f"<code>{html.quote(str(item.get('kind') or ''))}</code> | "
                f"<code>{html.quote(str(user_id))}</code> | {html.quote(username)}\n"
                f"{html.quote(str(item.get('text') or ''))}"
            )
    return "\n\n".join(lines), total_pages


class BanGuardMiddleware(BaseMiddleware):
    def __init__(self, cooldown_seconds: float = 5.0) -> None:
        self.cooldown_seconds = cooldown_seconds

    async def __call__(self, handler, event, data):
        from_user = getattr(event, "from_user", None)
        if not from_user:
            return await handler(event, data)
        if from_user.id in SPECIAL_ADMINS:
            return await handler(event, data)

        ban_row = get_ban_row(int(from_user.id))
        if not ban_row:
            return await handler(event, data)

        if isinstance(event, types.CallbackQuery):
            data_text = str(getattr(event, "data", "") or "")
            if data_text.startswith("unban_check:"):
                return await handler(event, data)
            try:
                await event.answer("Ты забанен.", show_alert=True)
            except Exception:
                pass
            return None

        if isinstance(event, types.Message):
            text = str(getattr(event, "text", "") or "").strip().lower()
            if text == "/start buy_unban" or text == "/start@griskbot buy_unban":
                return await handler(event, data)
            chat_id = getattr(getattr(event, "chat", None), "id", None)
            key = (int(from_user.id), int(chat_id or from_user.id))
            now = time.time()
            last = float(BAN_REPLY_COOLDOWN.get(key, 0.0) or 0.0)
            if now - last >= self.cooldown_seconds:
                BAN_REPLY_COOLDOWN[key] = now
                try:
                    await event.answer(
                        build_ban_text(int(from_user.id)),
                        reply_markup=build_ban_markup(),
                    )
                except Exception:
                    pass
            return None

        return None


class AppLogMessageMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: types.Message, data):
        try:
            text = str(getattr(event, "text", "") or "").strip()
            kind = "command" if text.startswith("/") else "message"
            append_app_log(
                kind=kind,
                user_id=getattr(getattr(event, "from_user", None), "id", None),
                username=getattr(getattr(event, "from_user", None), "username", None),
                chat_id=getattr(getattr(event, "chat", None), "id", None),
                text=text[:1000],
            )
        except Exception:
            pass
        return await handler(event, data)


class AppLogCallbackMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: types.CallbackQuery, data):
        try:
            append_app_log(
                kind="callback",
                user_id=getattr(getattr(event, "from_user", None), "id", None),
                username=getattr(getattr(event, "from_user", None), "username", None),
                chat_id=getattr(
                    getattr(getattr(event, "message", None), "chat", None), "id", None
                ),
                text=str(getattr(event, "data", "") or "")[:1000],
            )
        except Exception:
            pass
        return await handler(event, data)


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
        text = str(getattr(event, "text", "") or "").strip()
        if not text.startswith("/"):
            return await handler(event, data)

        if event.from_user and event.from_user.id in SPECIAL_ADMINS:
            return await handler(event, data)

        chat_id = getattr(event.chat, "id", None) or getattr(
            event.from_user, "id", None
        )
        if chat_id is None:
            return await handler(event, data)

        now = time.time()
        retry_until = MESSAGE_RATE_RETRY_UNTIL.get(chat_id)
        if retry_until and now < retry_until:
            return None

        timestamps = MESSAGE_RATE_WINDOWS.get(chat_id, [])
        timestamps = [ts for ts in timestamps if now - ts <= self.window_seconds]

        if len(timestamps) >= self.max_messages:
            remaining = max(
                1, int(math.ceil(self.window_seconds - (now - timestamps[0])))
            )
            MESSAGE_RATE_RETRY_UNTIL[chat_id] = now + remaining
            last_warn = MESSAGE_RATE_LAST_WARN.get(chat_id, 0.0)
            if now - last_warn >= self.warn_cooldown:
                MESSAGE_RATE_LAST_WARN[chat_id] = now
                try:
                    await event.answer(
                        f"{E.waiting} <b>Достигнут лимит по сообщениям.</b>\n{gline()}\n"
                        f"{E.info} Ждите {remaining} секунд перед следующим сообщением"
                    )
                except Exception:
                    pass
            MESSAGE_RATE_WINDOWS[chat_id] = timestamps
            return None

        timestamps.append(now)
        MESSAGE_RATE_WINDOWS[chat_id] = timestamps
        return await handler(event, data)


class CallbackRateLimitMiddleware(BaseMiddleware):
    def __init__(self, min_delay: float = 0.5) -> None:
        self.min_delay = min_delay

    async def __call__(self, handler, event: types.CallbackQuery, data):
        if event.from_user and event.from_user.id in SPECIAL_ADMINS:
            return await handler(event, data)

        user_id = str(getattr(getattr(event, "from_user", None), "id", "unknown"))
        now = time.time()
        last = CALLBACK_LAST_ACTION_TIME.get(user_id, 0.0)
        if now - last < self.min_delay:
            try:
                await event.answer(f"{E.waiting} Подожди немного...", show_alert=False)
            except Exception:
                pass
            return None
        CALLBACK_LAST_ACTION_TIME[user_id] = now

        chat_id = None
        if event.message:
            chat_id = getattr(event.message.chat, "id", None)
        if chat_id is None and event.from_user:
            chat_id = event.from_user.id

        retry_until = CALLBACK_RETRY_UNTIL.get(chat_id)
        if chat_id is not None and retry_until and now < retry_until:
            remaining = max(1, int(retry_until - now))
            try:
                await event.answer(
                    f"Ждите, лимит телеграм ({remaining} сек)",
                    show_alert=False,
                )
            except Exception:
                pass
            return None

        try:
            return await handler(event, data)
        except TelegramRetryAfter as e:
            secs = int(getattr(e, "retry_after", 0) or 0)
            if chat_id is not None and secs > 0:
                CALLBACK_RETRY_UNTIL[chat_id] = time.time() + secs
            try:
                await event.answer(
                    f"Ждите, лимит телеграм. Повтор через {secs} сек.",
                    show_alert=False,
                )
            except Exception:
                pass
            return None
        except Exception as e:
            msg = str(e).lower()
            match = re.search(r"retry[_\\s-]*after[:=\\s]*([0-9]+)", msg)
            secs = int(match.group(1)) if match else 0
            if chat_id is not None and secs > 0:
                CALLBACK_RETRY_UNTIL[chat_id] = time.time() + secs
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
            if secs > 0 or any(key in msg for key in spam_or_edit_errors):
                try:
                    text = (
                        f"Ждите, лимит телеграм. Повтор через {secs} сек."
                        if secs > 0
                        else "Ждите, лимит телеграм"
                    )
                    await event.answer(text, show_alert=False)
                except Exception:
                    pass
                return None
            raise


app_context.dp.message.outer_middleware(BanGuardMiddleware())
app_context.dp.callback_query.outer_middleware(BanGuardMiddleware())
app_context.dp.message.outer_middleware(MessageRateLimitMiddleware())
app_context.dp.callback_query.outer_middleware(CallbackRateLimitMiddleware())


async def gsname(name: str, id: int) -> str:
    if len(name) > 13:
        name = name[:13] + "..."
    return f'<a href="tg://user?id={id}">{name}</a>'


async def notify_user_event(user_id: int | str, text: str):
    try:
        await bot.send_message(int(user_id), text)
    except Exception:
        pass


def game_is_expired(game: dict) -> bool:
    ts = int(game.get("updated_at", game.get("created_at", 0)) or 0)
    return bool(ts) and int(time.time()) - ts >= GAME_INACTIVITY_TIMEOUT


def touch_game(game: dict) -> dict:
    now_ts = int(time.time())
    game["updated_at"] = now_ts
    game.setdefault("created_at", now_ts)
    return game


def get_ochko_lock(uid: str) -> asyncio.Lock:
    lock = OCHKO_LOCKS.get(str(uid))
    if lock is None:
        lock = asyncio.Lock()
        OCHKO_LOCKS[str(uid)] = lock
    return lock


def make_ochko_deck() -> list[str]:
    suits = ["♠", "♥", "♦", "♣"]
    ranks = ["A", "K", "Q", "J", "10", "9", "8", "7", "6", "5", "4", "3", "2"]
    deck = [f"{rank}{suit}" for suit in suits for rank in ranks]
    random.shuffle(deck)
    return deck


def ochko_hand_value(cards: list[str]) -> int:
    total = 0
    aces = 0
    for card in cards:
        rank = str(card)[:-1]
        if rank == "A":
            aces += 1
        elif rank == "J":
            total += 2
        elif rank == "Q":
            total += 3
        elif rank == "K":
            total += 4
        else:
            total += int(rank)
    total += aces
    while aces > 0 and total + 10 <= 21:
        total += 10
        aces -= 1
    return total


def draw_ochko_card(deck: list[str]) -> str:
    if not deck:
        deck.extend(make_ochko_deck())
    return str(deck.pop())


def render_ochko_hand(cards: list[str], reveal_all: bool) -> str:
    if not cards:
        return "-"
    if reveal_all:
        return f"{' '.join(cards)} ({ochko_hand_value(cards)})"
    return f"{cards[0]} {E.question} (?)"


def build_ochko_keyboard(owner_id: str, game_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.check_mark} Взять",
                    callback_data=f"ochko:hit:{owner_id}:{game_id}",
                ),
                InlineKeyboardButton(
                    text=f"{E.money} Стоп",
                    callback_data=f"ochko:stand:{owner_id}:{game_id}",
                ),
            ],
        ]
    )


def build_ochko_confirm_keyboard(owner_id: str, game_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.check_mark} Начать",
                    callback_data=f"ochko:start:{owner_id}:{game_id}",
                ),
                InlineKeyboardButton(
                    text=f"{E.no} Отмена",
                    callback_data=f"ochko:cancel:{owner_id}:{game_id}",
                ),
            ]
        ]
    )


def render_ochko_text(
    player_link: str, game: dict, reveal_dealer: bool, footer: str = ""
) -> str:
    bet = int(game.get("bet", 0) or 0)
    dealer_cards = list(game.get("dealer", []))
    player_cards = list(game.get("player", []))
    text = (
        f"{E.card} <b>{player_link}, игра «Очко».</b>\n{gline()}\n"
        f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n\n"
        f"{E.people} <b>Дилер:</b>\n{render_ochko_hand(dealer_cards, reveal_all=reveal_dealer)}\n\n"
        f"{E.person} <b>Ты:</b>\n{render_ochko_hand(player_cards, reveal_all=True)}"
    )
    if footer:
        text += f"\n\n{footer}"
    return text


def resolve_ochko_outcome(game: dict) -> tuple[str, int, int, int]:
    dealer_cards = list(game.get("dealer", []))
    deck = list(game.get("deck", []))
    while ochko_hand_value(dealer_cards) < 17:
        dealer_cards.append(draw_ochko_card(deck))
    game["dealer"] = dealer_cards
    game["deck"] = deck

    player_value = ochko_hand_value(list(game.get("player", [])))
    dealer_value = ochko_hand_value(dealer_cards)
    bet = int(game.get("bet", 0) or 0)

    if player_value > 21:
        return "lose", 0, player_value, dealer_value
    if dealer_value > 21 or player_value > dealer_value:
        return "win", bet * 2, player_value, dealer_value
    if player_value < dealer_value:
        return "lose", 0, player_value, dealer_value
    return "push", bet, player_value, dealer_value


def build_ochko_result_footer(
    outcome: str, payout: int, player_value: int, dealer_value: int
) -> str:
    score_line = f"{E.card} <b>Счёт:</b> ты {player_value} / дилер {dealer_value}"
    if outcome == "win":
        return (
            f"{E.fire} <b>Ты выиграл.</b>\n"
            f"{E.money} <b>Начислено:</b> {format_balance(payout)} rBits\n"
            f"{score_line}"
        )
    if outcome == "lose":
        return f"{E.no} <b>Ставка проиграна.</b>\n{score_line}"
    return (
        f"{E.money} <b>Ничья, ставка возвращена:</b> {format_balance(payout)} rBits\n"
        f"{score_line}"
    )


async def expire_inactive_games_for_user(user_id: str):
    now_ts = int(time.time())
    data = await load_data(user_id)
    changed = False

    tower = data.get("tower")
    if (
        isinstance(tower, dict)
        and tower.get("state") == "playing"
        and game_is_expired(tower)
    ):
        bet = int(tower.get("bet", 0) or 0)
        level = int(tower.get("level", 0) or 0)
        mines = int(tower.get("mines", 1) or 1)
        if level > 0:
            payout = round(bet * compute_tower_multiplier(level, mines))
            data["rbits"] = int(data.get("rbits", 0) or 0) + payout
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + payout
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "tower", bet, "collected", payout)
            await notify_user_event(
                user_id,
                f"{E.waiting} <b>Игра «Башня» завершена по таймауту.</b>\n{gline()}\n"
                f"{E.money} <b>Автозабор:</b> {format_balance(payout)} rBits",
            )
        else:
            data["rbits"] = int(data.get("rbits", 0) or 0) + bet
            push_game_history(data, "tower", bet, "cancelled", 0)
            await notify_user_event(
                user_id,
                f"{E.waiting} <b>Игра «Башня» завершена по таймауту.</b>\n{gline()}\n"
                f"{E.money} <b>Возвращено:</b> {format_balance(bet)} rBits",
            )
        data.pop("tower", None)
        changed = True

    gold_game = data.get("gold_game")
    if (
        isinstance(gold_game, dict)
        and gold_game.get("state") == "playing"
        and game_is_expired(gold_game)
    ):
        stake = int(gold_game.get("stake", 0) or 0)
        level = int(gold_game.get("current_level", 0) or 0)
        if level > 0:
            payout = int(round(stake * GOLD_MULTIPLIERS[level - 1]))
            data["rbits"] = int(data.get("rbits", 0) or 0) + payout
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + payout
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "gold", stake, "collected", payout)
            await notify_user_event(
                user_id,
                f"{E.waiting} <b>Игра «Золото» завершена по таймауту.</b>\n{gline()}\n"
                f"{E.money} <b>Автозабор:</b> {format_balance(payout)} rBits",
            )
        else:
            data["rbits"] = int(data.get("rbits", 0) or 0) + stake
            push_game_history(data, "gold", stake, "cancelled", 0)
            await notify_user_event(
                user_id,
                f"{E.waiting} <b>Игра «Золото» завершена по таймауту.</b>\n{gline()}\n"
                f"{E.money} <b>Возвращено:</b> {format_balance(stake)} rBits",
            )
        data.pop("gold_game", None)
        changed = True

    expired_diamond_ids = []
    for game_id, state in list(DIAMOND_GAMES.items()):
        if str(state.get("uid")) != str(user_id) or state.get("state") != "playing":
            continue
        if not game_is_expired(state):
            continue
        bet = int(state.get("bet", 0) or 0)
        level = int(state.get("level", 0) or 0)
        if level > 0:
            payout = int(
                round(int(state.get("bet", 0) or 0) * diamond_total_multiplier(state))
            )
            data["rbits"] = int(data.get("rbits", 0) or 0) + payout
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + payout
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "diamond", bet, "collected", payout)
            await notify_user_event(
                user_id,
                f"{E.waiting} <b>Игра «Алмазы» завершена по таймауту.</b>\n{gline()}\n"
                f"{E.money} <b>Автозабор:</b> {format_balance(payout)} rBits",
            )
        else:
            data["rbits"] = int(data.get("rbits", 0) or 0) + bet
            push_game_history(data, "diamond", bet, "cancelled", 0)
            await notify_user_event(
                user_id,
                f"{E.waiting} <b>Игра «Алмазы» завершена по таймауту.</b>\n{gline()}\n"
                f"{E.money} <b>Возвращено:</b> {format_balance(bet)} rBits",
            )
        expired_diamond_ids.append(game_id)
        changed = True
    for game_id in expired_diamond_ids:
        cleanup_diamond_game(game_id)

    expired_mines_ids = []
    for game_id, game in list(MINES_GAMES.items()):
        if str(game.get("owner")) != str(user_id) or game.get("state") != "playing":
            continue
        if not game_is_expired(game):
            continue
        bet = int(game.get("bet", 0) or 0)
        opened = len(game.get("opened", []))
        if opened > 0:
            multipliers = get_mines_multipliers(int(game.get("mines_count", 1) or 1))
            payout = round(int(game.get("bet", 0) or 0) * multipliers[opened])
            data["rbits"] = int(data.get("rbits", 0) or 0) + payout
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + payout
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "mines", bet, "collected", payout)
            await notify_user_event(
                user_id,
                f"{E.waiting} <b>Игра «Мины» завершена по таймауту.</b>\n{gline()}\n"
                f"{E.money} <b>Автозабор:</b> {format_balance(payout)} rBits",
            )
        else:
            data["rbits"] = int(data.get("rbits", 0) or 0) + bet
            push_game_history(data, "mines", bet, "cancelled", 0)
            await notify_user_event(
                user_id,
                f"{E.waiting} <b>Игра «Мины» завершена по таймауту.</b>\n{gline()}\n"
                f"{E.money} <b>Возвращено:</b> {format_balance(bet)} rBits",
            )
        expired_mines_ids.append(game_id)
        changed = True
    for game_id in expired_mines_ids:
        MINES_GAMES.pop(game_id, None)

    football = ACTIVE_FOOTBALL_GAMES.get(str(user_id))
    if football and game_is_expired(football):
        bet = int(football.get("bet", 0) or 0)
        data["rbits"] = int(data.get("rbits", 0) or 0) + bet
        push_game_history(data, "football", bet, "cancelled", 0)
        ACTIVE_FOOTBALL_GAMES.pop(str(user_id), None)
        changed = True
        await notify_user_event(
            user_id,
            f"{E.waiting} <b>Игра «Футбол» завершена по таймауту.</b>\n{gline()}\n"
            f"{E.money} <b>Возвращено:</b> {format_balance(bet)} rBits",
        )

    basket = ACTIVE_COIN_GAMES.get(str(user_id))
    if basket and game_is_expired(basket):
        bet = int(basket.get("bet", 0) or 0)
        data["rbits"] = int(data.get("rbits", 0) or 0) + bet
        ACTIVE_COIN_GAMES.pop(str(user_id), None)
        changed = True
        await notify_user_event(
            user_id,
            f"{E.waiting} <b>Игра «Баскет» завершена по таймауту.</b>\n{gline()}\n"
            f"{E.money} <b>Возвращено:</b> {format_balance(bet)} rBits",
        )

    darts = ACTIVE_DARTS_GAMES.get(str(user_id))
    if darts and game_is_expired(darts):
        bet = int(darts.get("bet", 0) or 0)
        data["rbits"] = int(data.get("rbits", 0) or 0) + bet
        ACTIVE_DARTS_GAMES.pop(str(user_id), None)
        changed = True
        await notify_user_event(
            user_id,
            f"{E.waiting} <b>Игра «Дартс» завершена по таймауту.</b>\n{gline()}\n"
            f"{E.money} <b>Возвращено:</b> {format_balance(bet)} rBits",
        )

    expired_ochko_ids = []
    for game_id, game in list(OCHKO_GAMES.items()):
        if str(game.get("owner_id")) != str(user_id):
            continue
        if game.get("state") != "playing" or not game_is_expired(game):
            continue
        bet = int(game.get("bet", 0) or 0)
        outcome, payout, player_value, dealer_value = resolve_ochko_outcome(game)
        if outcome == "win":
            data["rbits"] = int(data.get("rbits", 0) or 0) + payout
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + payout
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "ochko", bet, "won", payout)
            result_text = (
                f"{E.money} <b>Начислено:</b> {format_balance(payout)} rBits\n"
                f"{E.card} <b>Счет:</b> ты {player_value} / дилер {dealer_value}"
            )
        elif outcome == "lose":
            data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "ochko", bet, "lost", 0)
            result_text = (
                f"{E.no} <b>Ставка проиграна.</b>\n"
                f"{E.card} <b>Счет:</b> ты {player_value} / дилер {dealer_value}"
            )
        else:
            data["rbits"] = int(data.get("rbits", 0) or 0) + bet
            push_game_history(data, "ochko", bet, "cancelled", 0)
            result_text = (
                f"{E.money} <b>Ничья, ставка возвращена:</b> {format_balance(bet)} rBits\n"
                f"{E.card} <b>Счет:</b> ты {player_value} / дилер {dealer_value}"
            )
        expired_ochko_ids.append(str(game_id))
        changed = True
        await notify_user_event(
            user_id,
            f"{E.waiting} <b>Игра «Очко» завершена по таймауту.</b>\n{gline()}\n{result_text}",
        )
    for game_id in expired_ochko_ids:
        OCHKO_GAMES.pop(str(game_id), None)

    if changed:
        await save_data(user_id, data)


def format_balance(balance):
    balance = float(balance)
    if balance == 0:
        return "0"
    exponent = int(math.log10(abs(balance)))
    group = exponent // 3
    scaled_balance = balance / (10 ** (group * 3))
    formatted_balance = f"{scaled_balance:.2f}"
    suffix = "к" * group
    return formatted_balance.rstrip("0").rstrip(".") + suffix


def parse_bet_input(arg: str) -> int:
    if arg is None:
        return -1

    s = str(arg).strip().lower()
    s = s.replace(" ", "").replace("_", "")
    m = re.fullmatch(r"([0-9]+(?:[.,][0-9]+)?)([kк]*)", s)
    if not m:
        return -1

    num_str, k_suffix = m.groups()
    num_str = num_str.replace(",", ".")
    try:
        num = Decimal(num_str)
    except Exception:
        return -1

    multiplier = Decimal(1000) ** len(k_suffix)
    result = num * multiplier

    try:
        return int(result)
    except Exception:
        return -1


def _normalize_ts_to_seconds(ts: Any) -> int:
    try:
        value = int(float(ts))
    except Exception:
        return 0
    if value > 10_000_000_000:
        return value // 1000
    return value


def format_game_ts(ts: Any) -> str:
    sec = _normalize_ts_to_seconds(ts)
    if sec <= 0:
        sec = int(time.time())
    return datetime.fromtimestamp(sec).strftime("%d-%m-%Y %H:%M:%S")


def push_game_history(
    data: dict,
    game_key: str,
    bet: Any,
    result: str,
    win: Any = 0,
    title: str | None = None,
    ts: int | None = None,
):
    if not isinstance(data, dict):
        return

    history = data.get("games_history")
    if not isinstance(history, list):
        history = []
        data["games_history"] = history

    history.insert(
        0,
        {
            "id": secrets.token_hex(6),
            "game": str(game_key),
            "title": title or GAME_TITLES.get(str(game_key), f"{E.gamepad} Игра"),
            "bet": int(float(bet or 0)),
            "result": str(result or "cancelled"),
            "win": int(float(win or 0)),
            "ts": int(ts or time.time()),
        },
    )
    if len(history) > 1200:
        del history[1200:]


async def ensure_user_data_exists(uid: str) -> dict:
    data = await load_data(uid)
    if not data:
        await create_user_data(uid)
        data = await load_data(uid) or {}
    return data or {}


def _iter_user_active_games(uid: str, data: dict) -> list[dict]:
    active_games = []

    gold_game = data.get("gold_game")
    if isinstance(gold_game, dict) and gold_game.get("state") == "playing":
        active_games.append(
            {"kind": "gold", "game_id": "current", "title": GAME_TITLES["gold"]}
        )

    tower = data.get("tower")
    if isinstance(tower, dict) and tower.get("state") == "playing":
        active_games.append(
            {"kind": "tower", "game_id": "current", "title": GAME_TITLES["tower"]}
        )

    for game_id, state in DIAMOND_GAMES.items():
        if str(state.get("uid")) == str(uid) and state.get("state") == "playing":
            active_games.append(
                {
                    "kind": "diamond",
                    "game_id": str(game_id),
                    "title": GAME_TITLES["diamond"],
                }
            )

    for game_id, game in MINES_GAMES.items():
        if str(game.get("owner")) == str(uid) and game.get("state") == "playing":
            active_games.append(
                {
                    "kind": "mines",
                    "game_id": str(game_id),
                    "title": GAME_TITLES["mines"],
                }
            )

    football = ACTIVE_FOOTBALL_GAMES.get(str(uid))
    if isinstance(football, dict) and football.get("game_id"):
        active_games.append(
            {
                "kind": "football",
                "game_id": str(football.get("game_id")),
                "title": GAME_TITLES["football"],
            }
        )

    for game_id, game in OCHKO_GAMES.items():
        if str(game.get("owner_id")) == str(uid) and game.get("state") == "playing":
            active_games.append(
                {
                    "kind": "ochko",
                    "game_id": str(game_id),
                    "title": GAME_TITLES["ochko"],
                }
            )

    return active_games


def build_recent_games_keyboard(
    uid: str, active_games: list[dict]
) -> InlineKeyboardMarkup:
    rows = []
    for item in active_games[:8]:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{E.right_side} {item['title']}",
                    callback_data=f"gres:{uid}:{item['kind']}:{item['game_id']}",
                )
            ]
        )

    rows.append(
        [
            InlineKeyboardButton(
                text=f"{E.calendar} История игр", callback_data=f"ghist:{uid}:1"
            ),
            InlineKeyboardButton(
                text=f"{E.bar_chart} Статистика", callback_data=f"gstat:{uid}"
            ),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_history_keyboard(
    uid: str, page: int, total_pages: int
) -> InlineKeyboardMarkup:
    rows = []
    if total_pages > 1:
        nav = []
        if page > 1:
            nav.append(
                InlineKeyboardButton(
                    text=f"{E.right_side} Назад",
                    callback_data=f"ghist:{uid}:{page - 1}",
                )
            )
        nav.append(
            InlineKeyboardButton(
                text=f"{page}/{total_pages}", callback_data="history_noop"
            )
        )
        if page < total_pages:
            nav.append(
                InlineKeyboardButton(
                    text=f"{E.right_side} Далее",
                    callback_data=f"ghist:{uid}:{page + 1}",
                )
            )
        rows.append(nav)

    rows.append(
        [
            InlineKeyboardButton(text=f"{E.hi} Главная", callback_data=f"ghome:{uid}"),
            InlineKeyboardButton(
                text=f"{E.bar_chart} Статистика", callback_data=f"gstat:{uid}"
            ),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_stats_keyboard(uid: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.hi} Главная", callback_data=f"ghome:{uid}"
                ),
                InlineKeyboardButton(
                    text=f"{E.calendar} История", callback_data=f"ghist:{uid}:1"
                ),
            ]
        ]
    )


async def build_recent_games_payload(uid: str):
    data = await ensure_user_data_exists(uid)
    active_games = _iter_user_active_games(uid, data)
    if active_games:
        active_lines = [f"{E.right_side} {item['title']}" for item in active_games[:8]]
        active_text = "\n".join(active_lines)
    else:
        active_text = f"{E.info} Сейчас активных игр нет."

    text = (
        f"{E.calendar} <b>Игровая история</b>\n{gline()}\n"
        f"<blockquote>{E.info} Здесь можно открыть историю завершенных игр, посмотреть статистику и продолжить активные игры.</blockquote>\n\n"
        f"{active_text}"
    )
    kb = build_recent_games_keyboard(uid, active_games)
    return data, active_games, text, kb


def render_history_page_text(
    player_name_html: str, history: list[dict], page: int
) -> str:
    total = len(history)
    total_pages = max(1, math.ceil(total / GAME_HISTORY_PAGE_SIZE))
    page = max(1, min(page, total_pages))
    start = (page - 1) * GAME_HISTORY_PAGE_SIZE
    end = start + GAME_HISTORY_PAGE_SIZE
    chunk = history[start:end]

    lines = [f"{E.calendar} <b>{player_name_html}, история игр</b>", gline()]
    if not chunk:
        lines.append(f"{E.info} Пока нет завершенных игр.")
    else:
        for index, item in enumerate(chunk):
            if not isinstance(item, dict):
                continue
            title = item.get("title") or GAME_TITLES.get(
                str(item.get("game") or ""), f"{E.gamepad} Игра"
            )
            lines.append(f"{title} • {format_game_ts(item.get('ts', 0))}")
            lines.append(
                f"{E.flying_money} Ставка: {format_balance(item.get('bet', 0))} rBits"
            )
            lines.append(
                GAME_RESULT_TEXT.get(
                    str(item.get("result") or ""),
                    f"{E.info} Игра завершена.",
                )
            )
            win_amount = int(item.get("win", 0) or 0)
            if win_amount > 0:
                lines.append(f"{E.money} Выплата: {format_balance(win_amount)} rBits")
            if index != len(chunk) - 1:
                lines.append(GAME_SEPARATOR)

    lines.append("")
    lines.append(f"{E.right_side} Страница {page}/{total_pages}")
    return "\n".join(lines)


def render_stats_text(player_name_html: str, history: list[dict]) -> str:
    wins = 0
    losses = 0
    cancelled = 0
    total_bet = 0
    total_win = 0
    per_game = {}

    for item in history:
        if not isinstance(item, dict):
            continue
        result = str(item.get("result") or "")
        bet = int(item.get("bet", 0) or 0)
        win = int(item.get("win", 0) or 0)
        title = str(
            item.get("title") or GAME_TITLES.get(item.get("game"), f"{E.gamepad} Игра")
        )
        total_bet += bet
        total_win += win

        stat = per_game.setdefault(
            title, {"played": 0, "won": 0, "lost": 0, "cancelled": 0}
        )
        stat["played"] += 1

        if result in {"won", "collected"}:
            wins += 1
            stat["won"] += 1
        elif result == "lost":
            losses += 1
            stat["lost"] += 1
        else:
            cancelled += 1
            stat["cancelled"] += 1

    lines = [
        f"{E.bar_chart} <b>{player_name_html}, статистика игр</b>",
        gline(),
        f"{E.gamepad} Всего игр: {len(history)}",
        f"{E.check_mark} Выиграно: {wins}",
        f"{E.no} Проиграно: {losses}",
        f"{E.stop2} Отменено: {cancelled}",
        f"{E.flying_money} Сумма ставок: {format_balance(total_bet)} rBits",
        f"{E.money} Сумма выплат: {format_balance(total_win)} rBits",
    ]

    if per_game:
        lines.append(GAME_SEPARATOR)
        for game_title, stat in per_game.items():
            lines.append(
                f"{game_title}: {E.gamepad} {stat['played']} | {E.check_mark} {stat['won']} | {E.no} {stat['lost']} | {E.stop2} {stat['cancelled']}"
            )

    return "\n".join(lines)


async def create_user_data(user_id):
    data = {
        "rbits": 0,
        "xpots": 0,
        "lost_coins": 0,
        "won_coins": 0,
        "status": 0,
        "registred_date": datetime.now().strftime("%d-%m-%Y %H:%M"),
        "referrals": 0,
        "refferals": 0,
        "played_games": 0,
    }
    await save_data(str(user_id), data)


def default_captcha_settings() -> dict:
    return {
        "enabled": False,
        "auto_enabled": False,
        "recent_new_users": [],
    }


async def get_captcha_settings() -> dict:
    data = await load_existing_data(CAPTCHA_SETTINGS_KEY)
    if not isinstance(data, dict):
        return default_captcha_settings()

    settings = default_captcha_settings()
    settings["enabled"] = bool(data.get("enabled", False))
    settings["auto_enabled"] = bool(data.get("auto_enabled", False))
    raw_users = data.get("recent_new_users", [])
    if isinstance(raw_users, list):
        normalized = []
        for item in raw_users:
            if not isinstance(item, dict):
                continue
            uid = str(item.get("uid") or "").strip()
            ts = int(item.get("ts", 0) or 0)
            if uid and ts > 0:
                normalized.append({"uid": uid, "ts": ts})
        settings["recent_new_users"] = normalized
    return settings


async def save_captcha_settings(settings: dict):
    await save_data(CAPTCHA_SETTINGS_KEY, settings)


def captcha_is_active(settings: dict | None = None) -> bool:
    settings = settings or {}
    return bool(settings.get("enabled") or settings.get("auto_enabled"))


async def track_new_user_and_update_captcha(user_id: int | str) -> dict:
    settings = await get_captcha_settings()
    now_ts = int(time.time())
    uid = str(user_id)
    recent = []
    for item in settings.get("recent_new_users", []):
        ts = int(item.get("ts", 0) or 0)
        if now_ts - ts <= CAPTCHA_WINDOW_SECONDS and str(item.get("uid") or "") != uid:
            recent.append({"uid": str(item.get("uid") or ""), "ts": ts})
    recent.append({"uid": uid, "ts": now_ts})
    settings["recent_new_users"] = recent

    if len(recent) >= CAPTCHA_TRIGGER_COUNT and not settings.get("auto_enabled"):
        settings["auto_enabled"] = True
        for admin_id in SPECIAL_ADMINS:
            try:
                await bot.send_message(
                    admin_id,
                    f"{E.info} <b>Автокапча включена.</b>\n{gline()}\n"
                    f"{E.people} За минуту пришло {len(recent)} новых игроков.",
                )
            except Exception:
                pass

    await save_captcha_settings(settings)
    return settings


def build_captcha_image(code: str) -> BufferedInputFile:
    image = ImageCaptcha(width=280, height=90)
    image_bytes = image.generate(code).read()
    return BufferedInputFile(image_bytes, filename="captcha.png")


async def send_start_welcome(message: Message):
    photo = FSInputFile("logo.jpg")
    await message.answer_photo(
        photo,
        caption=f"{E.hi} <b>Приветствую, {await gsname(message.from_user.first_name, message.from_user.id)}!</b>\n\n<b>{E.dice} Это Риск — игровой телеграм бот.</b> Любишь позалипать в игры? Ты попал в правильное место!\n\n{E.gift} Играй, рискуй и <u>получай пользу для своего телеграм канала или чата!</u>\n\n<b>Готов? Тогда вызывай /game и погнали!</b>",
    )


async def show_exchange_private_hint(message: Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.strawberry} Открыть в личке",
                    url=f"https://t.me/{BOT_USERNAME}?start=exchange",
                )
            ]
        ]
    )
    return await message.reply(
        f"{E.exchange} {await gsname(message.from_user.first_name, message.from_user.id)}, раздел обмена работает в {html.link('личке с ботом', f'https://t.me/{BOT_USERNAME}?start=exchange')}.",
        reply_markup=kb,
        disable_web_page_preview=True,
    )


async def finish_new_user_start(message: Message, payload: str | None):
    user_id = message.from_user.id
    await create_user_data(user_id)
    data = await load_data(user_id)

    if payload and payload.startswith("ref_"):
        data = await activate_referral(user_id, data, payload)

    if payload and payload.startswith("check_"):
        return await show_check_claim_view(message, payload[6:])
    if payload == "donate":
        return await show_donate_menu(message)
    if payload == "exchange":
        if message.chat.type != "private":
            return await show_exchange_private_hint(message)
        data = await ensure_user_data_exists(str(user_id))
        return await message.answer(
            build_exchange_menu_text(data),
            reply_markup=build_exchange_menu_markup(),
        )

    return await send_start_welcome(message)


async def handle_error(username, error, error_user_id, error_code):
    await app_context.bot.send_message(
        "-1003797373047",
        f"Ошибка у @{username} [id: {error_user_id}]\n\nError: {error}",
    )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.bang} Сообщить о проблеме",
                    url="https://t.me/sollamon",
                )
            ],
        ]
    )

    await app_context.bot.send_message(
        error_user_id,
        f"{E.stop}<b> Ошибка!</b>\n\n<b>Код ошибки:</b> {error_code}",
        reply_markup=kb,
    )


async def load_data(key) -> Any:
    key = str(key)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS json_data (key TEXT PRIMARY KEY, value TEXT)"
        )
        cursor.execute("SELECT value FROM json_data WHERE key = ?", (str(key),))
        row = cursor.fetchone()
        data = json.loads(row["value"]) if row else None
        if data is None:
            await create_user_data(key)
            with sqlite3.connect(DB_PATH) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute(
                    "CREATE TABLE IF NOT EXISTS json_data (key TEXT PRIMARY KEY, value TEXT)"
                )
                cursor.execute("SELECT value FROM json_data WHERE key = ?", (str(key),))
                row = cursor.fetchone()
                return json.loads(row["value"]) if row else None
        return data


async def load_existing_data(key) -> Any:
    key = str(key)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM json_data WHERE key = ?", (key,))
        row = cursor.fetchone()
        return json.loads(row["value"]) if row else None


async def save_data(key, data: Any):
    key = str(key)
    json_str = json.dumps(data, ensure_ascii=False)
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS json_data (key TEXT PRIMARY KEY, value TEXT)"
        )
        cursor.execute(
            """
            INSERT INTO json_data (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
            (key, json_str),
        )
        conn.commit()


def log_exchange_order(user_id: str, order_type: str, price: int, amount: int):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO exchange_orders (user_id, order_type, price, amount)
            VALUES (?, ?, ?, ?)
            """,
            (str(user_id), str(order_type), float(price), float(amount)),
        )
        conn.commit()


def create_p2p_exchange_order(
    user_id: str, order_type: str, price: int, amount: int
) -> int:
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute(
            """
            INSERT INTO exchange_orders (user_id, order_type, price, amount)
            VALUES (?, ?, ?, ?)
            """,
            (str(user_id), str(order_type), int(price), int(amount)),
        )
        conn.commit()
        return int(cursor.lastrowid)


def list_p2p_exchange_orders(order_type: str, limit: int = 8) -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        order_sql = "price ASC, created_at ASC, id ASC"
        if str(order_type) == "p2p_buy":
            order_sql = "price DESC, created_at ASC, id ASC"
        rows = conn.execute(
            f"""
            SELECT id, user_id, order_type, price, amount, created_at
            FROM exchange_orders
            WHERE order_type = ? AND amount > 0
            ORDER BY {order_sql}
            LIMIT ?
            """,
            (str(order_type), int(limit)),
        ).fetchall()
    return [dict(row) for row in rows]


def list_user_p2p_exchange_orders(user_id: str) -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT id, user_id, order_type, price, amount, created_at
            FROM exchange_orders
            WHERE user_id = ? AND order_type IN ('p2p_buy', 'p2p_sell') AND amount > 0
            ORDER BY created_at DESC, id DESC
            """,
            (str(user_id),),
        ).fetchall()
    return [dict(row) for row in rows]


def get_p2p_exchange_order(order_id: int) -> dict | None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            """
            SELECT id, user_id, order_type, price, amount, created_at
            FROM exchange_orders
            WHERE id = ? AND order_type IN ('p2p_buy', 'p2p_sell') AND amount > 0
            LIMIT 1
            """,
            (int(order_id),),
        ).fetchone()
    return dict(row) if row else None


def update_p2p_exchange_order_amount(order_id: int, amount: int):
    with sqlite3.connect(DB_PATH) as conn:
        if int(amount) <= 0:
            conn.execute("DELETE FROM exchange_orders WHERE id = ?", (int(order_id),))
        else:
            conn.execute(
                "UPDATE exchange_orders SET amount = ? WHERE id = ?",
                (int(amount), int(order_id)),
            )
        conn.commit()


def delete_p2p_exchange_order(order_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM exchange_orders WHERE id = ?", (int(order_id),))
        conn.commit()


def build_exchange_order_label(order: dict) -> str:
    side = "Покупка" if str(order.get("order_type")) == "p2p_buy" else "Продажа"
    return (
        f"{side} • {format_balance(int(order.get('amount', 0) or 0))} xPots • "
        f"{format_balance(int(order.get('price', 0) or 0))} rBits"
    )


def _broker_clamp(value: float, minimum: float, maximum: float) -> float:
    return max(float(minimum), min(float(maximum), float(value)))


def _broker_round_rate(value: float) -> int:
    step = max(1, int(BROKER_RATE_ROUND_STEP))
    return int(round(float(value) / step) * step)


def get_dynamic_exchange_rates(force_refresh: bool = False) -> dict[str, Any]:
    now = time.time()
    cached = BROKER_RATE_CACHE.get("data")
    if (
        not force_refresh
        and cached
        and now - float(BROKER_RATE_CACHE.get("ts") or 0.0) < BROKER_RATE_CACHE_TTL
    ):
        return cached

    profiles = load_all_profiles()
    total_rbits = 0
    total_xpots = 0
    for _, data in profiles:
        if not isinstance(data, dict):
            continue
        total_rbits += int(float(data.get("rbits", 0) or 0))
        total_xpots += int(float(data.get("xpots", 0) or 0))

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        locked_row = conn.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN order_type = 'p2p_buy' THEN price * amount ELSE 0 END), 0) AS locked_buy_rbits,
                COALESCE(SUM(CASE WHEN order_type = 'p2p_sell' THEN amount ELSE 0 END), 0) AS locked_sell_xpots
            FROM exchange_orders
            WHERE amount > 0
            """
        ).fetchone()
        p2p_row = conn.execute(
            """
            SELECT
                AVG(CASE WHEN order_type = 'p2p_buy' THEN price END) AS avg_buy_order,
                AVG(CASE WHEN order_type = 'p2p_sell' THEN price END) AS avg_sell_order
            FROM exchange_orders
            WHERE order_type IN ('p2p_buy', 'p2p_sell') AND amount > 0
            """
        ).fetchone()
        broker_row = conn.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN order_type = 'buy_xpots' THEN amount ELSE 0 END), 0) AS broker_buy_amount,
                COALESCE(SUM(CASE WHEN order_type = 'sell_xpots' THEN amount ELSE 0 END), 0) AS broker_sell_amount
            FROM exchange_orders
            WHERE order_type IN ('buy_xpots', 'sell_xpots')
              AND datetime(created_at) >= datetime('now', '-24 hours')
            """
        ).fetchone()

    locked_buy_rbits = (
        float(locked_row["locked_buy_rbits"] or 0.0) if locked_row else 0.0
    )
    locked_sell_xpots = (
        float(locked_row["locked_sell_xpots"] or 0.0) if locked_row else 0.0
    )
    avg_buy_order = float(p2p_row["avg_buy_order"] or 0.0) if p2p_row else 0.0
    avg_sell_order = float(p2p_row["avg_sell_order"] or 0.0) if p2p_row else 0.0
    broker_buy_amount = (
        float(broker_row["broker_buy_amount"] or 0.0) if broker_row else 0.0
    )
    broker_sell_amount = (
        float(broker_row["broker_sell_amount"] or 0.0) if broker_row else 0.0
    )

    effective_rbits = total_rbits + locked_buy_rbits
    effective_xpots = total_xpots + locked_sell_xpots
    intrinsic_rate = (
        effective_rbits / max(effective_xpots, 1.0)
        if effective_xpots > 0
        else float(EXCHANGE_RATE_HINT)
    )

    p2p_prices = [value for value in (avg_buy_order, avg_sell_order) if value > 0]
    p2p_mid = (
        sum(p2p_prices) / len(p2p_prices) if p2p_prices else float(EXCHANGE_RATE_HINT)
    )
    market_anchor = (
        float(EXCHANGE_RATE_HINT) * 0.45 + intrinsic_rate * 0.35 + p2p_mid * 0.20
    )

    liquidity_ratio = effective_rbits / max(effective_xpots * market_anchor, 1.0)
    liquidity_factor = math.tanh((liquidity_ratio - 1.0) * 2.2)
    saturation_raw = (
        effective_xpots - max(effective_rbits / max(market_anchor, 1.0), 1.0)
    ) / max(effective_xpots, 1.0)
    saturation_factor = math.tanh(saturation_raw)
    demand_raw = (broker_buy_amount - broker_sell_amount) / max(
        broker_buy_amount + broker_sell_amount, 25.0
    )
    demand_factor = math.tanh(demand_raw * 1.5)
    p2p_factor = math.tanh((p2p_mid - float(EXCHANGE_RATE_HINT)) / 700.0)

    mid_rate = market_anchor
    mid_rate += liquidity_factor * 260.0
    mid_rate += demand_factor * 220.0
    mid_rate += p2p_factor * 180.0
    mid_rate -= saturation_factor * 170.0
    mid_rate = _broker_clamp(mid_rate, 2900.0, 4300.0)

    spread = 950.0 + abs(demand_factor) * 180.0 + abs(saturation_factor) * 150.0
    if avg_buy_order > 0 and avg_sell_order > 0:
        spread += min(220.0, abs(avg_sell_order - avg_buy_order) * 0.12)
    spread = _broker_clamp(spread, 800.0, 1450.0)

    sell_rate = _broker_round_rate(
        _broker_clamp(
            mid_rate - spread / 2.0,
            BROKER_MIN_SELL_RATE,
            BROKER_MAX_SELL_RATE,
        )
    )
    buy_rate = _broker_round_rate(
        _broker_clamp(
            mid_rate + spread / 2.0,
            BROKER_MIN_BUY_RATE,
            BROKER_MAX_BUY_RATE,
        )
    )
    if buy_rate - sell_rate < 700:
        buy_rate = _broker_round_rate(
            _broker_clamp(sell_rate + 700, BROKER_MIN_BUY_RATE, BROKER_MAX_BUY_RATE)
        )
    if buy_rate <= sell_rate:
        buy_rate = min(
            int(BROKER_MAX_BUY_RATE), sell_rate + int(BROKER_RATE_ROUND_STEP)
        )

    result = {
        "buy_rate": int(buy_rate),
        "sell_rate": int(sell_rate),
        "hint_rate": int(round(market_anchor)),
        "spread": int(buy_rate - sell_rate),
        "factors": {
            "liquidity": round(liquidity_factor, 3),
            "saturation": round(saturation_factor, 3),
            "demand": round(demand_factor, 3),
            "p2p": round(p2p_factor, 3),
        },
    }
    BROKER_RATE_CACHE["ts"] = now
    BROKER_RATE_CACHE["data"] = result
    return result


def build_exchange_my_orders_markup(orders: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for order in orders[:10]:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{E.no} #{int(order['id'])}",
                    callback_data=f"exchange_p2p_cancel:{int(order['id'])}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="Назад", callback_data="exchange_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_exchange_p2p_list_markup(
    orders: list[dict], side: str
) -> InlineKeyboardMarkup:
    rows = []
    action_text = "Купить" if side == "buy" else "Продать"
    broker_text = "Купить у брокера" if side == "buy" else "Продать брокеру"
    for order in orders[:8]:
        rows.append(
            [
                InlineKeyboardButton(
                    text=(
                        f"{E.flying_money} {action_text} "
                        f"{format_balance(int(order.get('amount', 0) or 0))} "
                        f"по {format_balance(int(order.get('price', 0) or 0))}"
                    ),
                    callback_data=f"exchange_p2p_take:{int(order['id'])}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=f"{E.bank} {broker_text}",
                callback_data=f"exchange_broker_menu:{side}",
            )
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text=f"{E.pencil} Создать заявку",
                callback_data=f"exchange_p2p_create:{side}",
            )
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text=f"{E.calendar} Мои заявки",
                callback_data="exchange_p2p_my",
            )
        ]
    )
    rows.append([InlineKeyboardButton(text="Назад", callback_data="exchange_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_exchange_p2p_orders(side: str) -> str:
    order_type = "p2p_sell" if side == "buy" else "p2p_buy"
    header = "Продажа xPots игроками" if side == "buy" else "Покупка xPots игроками"
    orders = list_p2p_exchange_orders(order_type, 8)
    lines = [f"{E.bar_chart} <b>{header}</b>", gline()]
    if not orders:
        lines.append(f"{E.info} <b>Активных заявок пока нет.</b>")
        return "\n".join(lines)

    for index, order in enumerate(orders, 1):
        owner_id = int(order["user_id"])
        try:
            chat = await bot.get_chat(owner_id)
            first_name = (
                getattr(chat, "first_name", None)
                or getattr(chat, "title", None)
                or str(owner_id)
            )
        except Exception:
            first_name = str(owner_id)
        lines.append(
            f"<b>{index}.</b> {await gsname(first_name, owner_id)} — "
            f"<code>{format_balance(int(order['amount']))} xPots</code> • "
            f"<code>{format_balance(int(order['price']))} rBits</code>"
        )
    return "\n".join(lines)


async def create_exchange_p2p_order(
    user_id: str, side: str, price_raw: str, amount_raw: str
) -> tuple[bool, str]:
    price = int(parse_bet_input(str(price_raw)))
    amount = int(parse_bet_input(str(amount_raw)))
    if price <= 0 or amount <= 0:
        return False, f"{E.no} <b>Цена и количество должны быть больше нуля.</b>"

    data = await ensure_user_data_exists(user_id)
    if side == "buy":
        total_cost = price * amount
        balance = int(data.get("rbits", 0) or 0)
        if balance < total_cost:
            return (
                False,
                f"{E.stop} <b>Не хватает rBits для создания заявки.</b>\n\n"
                f"<blockquote>{E.money} Нужно: {format_balance(total_cost)} rBits\n"
                f"{E.card} У тебя: {format_balance(balance)} rBits</blockquote>",
            )
        data["rbits"] = balance - total_cost
        await save_data(user_id, data)
        order_id = create_p2p_exchange_order(user_id, "p2p_buy", price, amount)
        return (
            True,
            f"{E.check_mark} <b>Заявка на покупку создана.</b>\n{gline()}\n"
            f"{E.link} <b>ID:</b> <code>{order_id}</code>\n"
            f"{E.diamond} <b>Количество:</b> {format_balance(amount)} xPots\n"
            f"{E.money} <b>Цена:</b> {format_balance(price)} rBits за 1 xPots\n"
            f"{E.out} <b>В резерве:</b> {format_balance(total_cost)} rBits",
        )

    balance = int(data.get("xpots", 0) or 0)
    if balance < amount:
        return (
            False,
            f"{E.stop} <b>Не хватает xPots для создания заявки.</b>\n\n"
            f"<blockquote>{E.diamond} Нужно: {format_balance(amount)} xPots\n"
            f"{E.card} У тебя: {format_balance(balance)} xPots</blockquote>",
        )
    data["xpots"] = balance - amount
    await save_data(user_id, data)
    order_id = create_p2p_exchange_order(user_id, "p2p_sell", price, amount)
    return (
        True,
        f"{E.check_mark} <b>Заявка на продажу создана.</b>\n{gline()}\n"
        f"{E.link} <b>ID:</b> <code>{order_id}</code>\n"
        f"{E.diamond} <b>Количество:</b> {format_balance(amount)} xPots\n"
        f"{E.money} <b>Цена:</b> {format_balance(price)} rBits за 1 xPots\n"
        f"{E.out} <b>В резерве:</b> {format_balance(amount)} xPots",
    )


async def cancel_exchange_p2p_order(user_id: str, order_id: int) -> tuple[bool, str]:
    order = get_p2p_exchange_order(order_id)
    if not order:
        return False, f"{E.no} <b>Заявка не найдена.</b>"
    if str(order["user_id"]) != str(user_id):
        return False, f"{E.stop} <b>Это не твоя заявка.</b>"

    amount = int(order.get("amount", 0) or 0)
    price = int(order.get("price", 0) or 0)
    data = await ensure_user_data_exists(user_id)
    if str(order.get("order_type")) == "p2p_buy":
        refund = amount * price
        data["rbits"] = int(data.get("rbits", 0) or 0) + refund
        refund_text = f"{format_balance(refund)} rBits"
    else:
        data["xpots"] = int(data.get("xpots", 0) or 0) + amount
        refund_text = f"{format_balance(amount)} xPots"
    await save_data(user_id, data)
    delete_p2p_exchange_order(order_id)
    return (
        True,
        f"{E.check_mark} <b>Заявка отменена.</b>\n{gline()}\n"
        f"{E.link} <b>ID:</b> <code>{order_id}</code>\n"
        f"{E.out} <b>Возвращено:</b> {refund_text}",
    )


async def execute_exchange_p2p_order(
    taker_id: str, order_id: int, amount_raw: str
) -> tuple[bool, str]:
    order = get_p2p_exchange_order(order_id)
    if not order:
        return False, f"{E.no} <b>Заявка не найдена.</b>"
    if str(order["user_id"]) == str(taker_id):
        return False, f"{E.stop} <b>Нельзя работать со своей заявкой.</b>"

    available = int(order.get("amount", 0) or 0)
    amount = (
        available
        if str(amount_raw).lower() == "all"
        else int(parse_bet_input(str(amount_raw)))
    )
    if amount <= 0:
        return False, f"{E.no} <b>Укажи количество больше нуля.</b>"
    if amount > available:
        return (
            False,
            f"{E.stop} <b>В заявке недостаточно xPots.</b>\n\n"
            f"<blockquote>{E.diamond} Доступно: {format_balance(available)} xPots</blockquote>",
        )

    price = int(order.get("price", 0) or 0)
    total_cost = amount * price
    owner_id = str(order["user_id"])
    owner_data = await ensure_user_data_exists(owner_id)
    taker_data = await ensure_user_data_exists(taker_id)

    if str(order.get("order_type")) == "p2p_sell":
        taker_balance = int(taker_data.get("rbits", 0) or 0)
        if taker_balance < total_cost:
            return (
                False,
                f"{E.stop} <b>Не хватает rBits для покупки.</b>\n\n"
                f"<blockquote>{E.money} Нужно: {format_balance(total_cost)} rBits\n"
                f"{E.card} У тебя: {format_balance(taker_balance)} rBits</blockquote>",
            )
        taker_data["rbits"] = taker_balance - total_cost
        taker_data["xpots"] = int(taker_data.get("xpots", 0) or 0) + amount
        owner_data["rbits"] = int(owner_data.get("rbits", 0) or 0) + total_cost
    else:
        taker_xpots = int(taker_data.get("xpots", 0) or 0)
        if taker_xpots < amount:
            return (
                False,
                f"{E.stop} <b>У тебя не хватает xPots.</b>\n\n"
                f"<blockquote>{E.diamond} Нужно: {format_balance(amount)} xPots\n"
                f"{E.card} У тебя: {format_balance(taker_xpots)} xPots</blockquote>",
            )
        taker_data["xpots"] = taker_xpots - amount
        taker_data["rbits"] = int(taker_data.get("rbits", 0) or 0) + total_cost
        owner_data["xpots"] = int(owner_data.get("xpots", 0) or 0) + amount

    await save_data(owner_id, owner_data)
    await save_data(taker_id, taker_data)
    update_p2p_exchange_order_amount(order_id, available - amount)

    action_text = (
        "Покупка выполнена"
        if str(order.get("order_type")) == "p2p_sell"
        else "Продажа выполнена"
    )
    return (
        True,
        f"{E.check_mark} <b>{action_text}.</b>\n{gline()}\n"
        f"{E.link} <b>Заявка:</b> <code>{order_id}</code>\n"
        f"{E.diamond} <b>Количество:</b> {format_balance(amount)} xPots\n"
        f"{E.money} <b>Сумма:</b> {format_balance(total_cost)} rBits",
    )


def build_exchange_rates_text() -> str:
    rates = get_dynamic_exchange_rates()
    return (
        f"{E.exchange} <b>Курс обмена</b>\n{gline()}\n"
        f"{E.up_trend} <b>Покупка xPots:</b> 1 xPots = {format_balance(rates['buy_rate'])} rBits\n"
        f"{E.down_trend} <b>Продажа xPots:</b> 1 xPots = {format_balance(rates['sell_rate'])} rBits\n"
        f"{E.info} <b>Ориентир:</b> 1 xPots ≈ {format_balance(rates['hint_rate'])} rBits\n"
        f"{E.bar_chart} <b>Спред:</b> {format_balance(rates['spread'])} rBits"
    )


def build_exchange_menu_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.bank} Купить xPots", callback_data="exchange_buy"
                ),
                InlineKeyboardButton(
                    text=f"{E.exchange} Продать xPots", callback_data="exchange_sell"
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.bar_chart} Курс", callback_data="exchange_rate"
                ),
                InlineKeyboardButton(
                    text=f"{E.calendar} Мои заявки", callback_data="exchange_p2p_my"
                ),
            ],
        ]
    )


def build_exchange_amount_markup(side: str, data: dict) -> InlineKeyboardMarkup:
    rows = []
    current_row = []
    amounts = [1, 5, 10, 25]
    rates = get_dynamic_exchange_rates()

    if side == "buy":
        balance = int(data.get("rbits", 0) or 0)
        max_amount = balance // max(1, int(rates["buy_rate"]))
    else:
        max_amount = int(data.get("xpots", 0) or 0)

    for amount in amounts:
        if amount <= max_amount:
            current_row.append(
                InlineKeyboardButton(
                    text=f"{amount} xPots",
                    callback_data=f"exchange_trade:{side}:{amount}",
                )
            )
    if current_row:
        rows.append(current_row)

    if max_amount > 0:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{E.money} Все ({format_balance(max_amount)})",
                    callback_data=f"exchange_trade:{side}:all",
                )
            ]
        )

    rows.append(
        [
            InlineKeyboardButton(
                text=f"{E.pencil} Вручную",
                callback_data=f"exchange_manual:{side}",
            )
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="exchange_menu",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_exchange_menu_text(data: dict) -> str:
    rates = get_dynamic_exchange_rates()
    return (
        f"{E.exchange} <b>Обменник</b>\n{gline()}\n"
        f"{E.money} <b>Баланс:</b> {format_balance(data.get('rbits', 0))} rBits\n"
        f"{E.diamond} <b>xPots:</b> {format_balance(data.get('xpots', 0))}\n\n"
        f"{E.up_trend} <b>Покупка:</b> по {format_balance(rates['buy_rate'])} rBits за 1 xPots\n"
        f"{E.down_trend} <b>Продажа:</b> по {format_balance(rates['sell_rate'])} rBits за 1 xPots\n\n"
        f"<blockquote>{E.info} Можно использовать кнопки ниже или команду <code>/exchange buy 5</code> / <code>/exchange sell 5</code>.\n"
        f"{E.calendar} Также доступны P2P-заявки игроков.</blockquote>"
    )


async def apply_exchange_trade(
    user_id: str, side: str, amount_raw: str
) -> tuple[bool, str]:
    data = await ensure_user_data_exists(user_id)
    rates = get_dynamic_exchange_rates(force_refresh=True)
    buy_rate = int(rates["buy_rate"])
    sell_rate = int(rates["sell_rate"])

    if str(amount_raw).lower() == "all":
        if side == "buy":
            amount = int(int(data.get("rbits", 0) or 0) // max(1, buy_rate))
        else:
            amount = int(data.get("xpots", 0) or 0)
    else:
        parsed = parse_bet_input(str(amount_raw))
        amount = int(parsed) if parsed > 0 else 0

    if amount <= 0:
        return False, f"{E.no} <b>Укажи количество больше нуля.</b>"

    if side == "buy":
        cost = amount * buy_rate
        balance = int(data.get("rbits", 0) or 0)
        if balance < cost:
            return (
                False,
                f"{E.stop} <b>На балансе недостаточно rBits.</b>\n\n"
                f"<blockquote>{E.money} Нужно: {format_balance(cost)} rBits\n"
                f"{E.card} У тебя: {format_balance(balance)} rBits</blockquote>",
            )

        data["rbits"] = balance - cost
        data["xpots"] = int(data.get("xpots", 0) or 0) + amount
        await save_data(user_id, data)
        log_exchange_order(user_id, "buy_xpots", buy_rate, amount)
        return (
            True,
            f"{E.check_mark} <b>Обмен выполнен.</b>\n{gline()}\n"
            f"{E.diamond} <b>Получено:</b> {format_balance(amount)} xPots\n"
            f"{E.up_trend} <b>Курс:</b> {format_balance(buy_rate)} rBits за 1 xPots\n"
            f"{E.out} <b>Списано:</b> {format_balance(cost)} rBits\n"
            f"<blockquote>{E.money} Баланс: {format_balance(data.get('rbits', 0))} rBits\n"
            f"{E.diamond} xPots: {format_balance(data.get('xpots', 0))}</blockquote>",
        )

    balance = int(data.get("xpots", 0) or 0)
    if balance < amount:
        return (
            False,
            f"{E.stop} <b>У тебя не хватает xPots для обмена.</b>\n\n"
            f"<blockquote>{E.diamond} Нужно: {format_balance(amount)} xPots\n"
            f"{E.card} У тебя: {format_balance(balance)} xPots</blockquote>",
        )

    payout = amount * sell_rate
    data["xpots"] = balance - amount
    data["rbits"] = int(data.get("rbits", 0) or 0) + payout
    await save_data(user_id, data)
    log_exchange_order(user_id, "sell_xpots", sell_rate, amount)
    return (
        True,
        f"{E.check_mark} <b>Обмен выполнен.</b>\n{gline()}\n"
        f"{E.money} <b>Начислено:</b> {format_balance(payout)} rBits\n"
        f"{E.down_trend} <b>Курс:</b> {format_balance(sell_rate)} rBits за 1 xPots\n"
        f"{E.out} <b>Списано:</b> {format_balance(amount)} xPots\n"
        f"<blockquote>{E.money} Баланс: {format_balance(data.get('rbits', 0))} rBits\n"
        f"{E.diamond} xPots: {format_balance(data.get('xpots', 0))}</blockquote>",
    )


def parse_duration(duration_raw: str) -> int | None:
    raw = str(duration_raw or "").strip().lower()
    if raw in {"", "perm", "forever", "permanent", "навсегда", "0"}:
        return None
    match = re.fullmatch(r"(\d+)([hd])", raw)
    if not match:
        return None
    amount = int(match.group(1))
    return amount * 3600 if match.group(2) == "h" else amount * 86400


def format_remaining(created_at: int, duration: int | None) -> str:
    if not duration:
        return "навсегда"
    remaining = max(0, int(created_at + duration - time.time()))
    days, rem = divmod(remaining, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}д")
    if hours:
        parts.append(f"{hours}ч")
    if minutes or not parts:
        parts.append(f"{minutes}м")
    return " ".join(parts)


def get_ban_row(user_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM banned WHERE user_id = ?", (int(user_id),)
        ).fetchone()
        if not row:
            return None
        created = int(row["created_at"] or 0)
        duration = row["duration"]
        if not duration:
            return row
        if created + int(duration) > int(time.time()):
            return row
        conn.execute("DELETE FROM banned WHERE user_id = ?", (int(user_id),))
        conn.commit()
        return None


def ban_user(user_id: int, duration: int | None, reason: str):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO banned (user_id, reason, created_at, duration)
            VALUES (?, ?, strftime('%s','now'), ?)
            """,
            (int(user_id), str(reason or "").strip(), duration),
        )
        conn.commit()


def unban_user(user_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM banned WHERE user_id = ?", (int(user_id),))
        conn.commit()


def _load_admin_rows_sync() -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT user_id, permissions, limits, created_at FROM admins ORDER BY user_id"
        ).fetchall()
    result = []
    for row in rows:
        try:
            permissions = json.loads(row["permissions"] or "{}")
        except Exception:
            permissions = {}
        try:
            limits = json.loads(row["limits"] or "{}")
        except Exception:
            limits = {}
        result.append(
            {
                "user_id": int(row["user_id"]),
                "permissions": permissions if isinstance(permissions, dict) else {},
                "limits": limits if isinstance(limits, dict) else {},
                "created_at": int(row["created_at"] or 0),
            }
        )
    return result


async def load_admin_rows() -> list[dict]:
    return await asyncio.to_thread(_load_admin_rows_sync)


async def get_admin_record(user_id: int) -> dict | None:
    user_id = int(user_id)
    for row in await load_admin_rows():
        if int(row["user_id"]) == user_id:
            return row
    return None


async def get_admin_ids() -> list[int]:
    return [int(row["user_id"]) for row in await load_admin_rows()]


async def user_is_admin(user_id: int) -> bool:
    user_id = int(user_id)
    return user_id in SPECIAL_ADMINS or user_id in await get_admin_ids()


async def has_admin_permission(user_id: int, permission: str) -> bool:
    user_id = int(user_id)
    if user_id in SPECIAL_ADMINS:
        return True
    admin = await get_admin_record(user_id)
    if not admin:
        return False
    permissions = dict(ADMIN_DEFAULT_PERMISSIONS)
    permissions.update(admin.get("permissions") or {})
    return bool(permissions.get(permission, False))


async def admin_limit_for(user_id: int, limit_key: str) -> int | None:
    user_id = int(user_id)
    if user_id in SPECIAL_ADMINS:
        return None
    admin = await get_admin_record(user_id)
    if not admin:
        return 0
    raw = (admin.get("limits") or {}).get(limit_key)
    if raw in (None, "", 0, "0"):
        return None
    try:
        daily_limit = int(raw)
    except Exception:
        return None
    spent_map = await load_existing_data(ADMIN_DAILY_LIMITS_KEY) or {}
    today_key = datetime.now().strftime("%Y-%m-%d")
    spent_today = ((spent_map.get(str(user_id)) or {}).get(today_key) or {}).get(
        limit_key, 0
    ) or 0
    try:
        spent_today = int(spent_today)
    except Exception:
        spent_today = 0
    return max(0, daily_limit - spent_today)


async def consume_admin_limit(user_id: int, limit_key: str, amount: int):
    user_id = int(user_id)
    amount = int(amount)
    if user_id in SPECIAL_ADMINS or amount <= 0:
        return
    spent_map = await load_existing_data(ADMIN_DAILY_LIMITS_KEY) or {}
    today_key = datetime.now().strftime("%Y-%m-%d")
    user_key = str(user_id)
    user_bucket = dict(spent_map.get(user_key) or {})
    day_bucket = dict(user_bucket.get(today_key) or {})
    current_spent = int(day_bucket.get(limit_key, 0) or 0)
    day_bucket[limit_key] = current_spent + amount
    user_bucket[today_key] = day_bucket
    spent_map[user_key] = user_bucket
    await save_data(ADMIN_DAILY_LIMITS_KEY, spent_map)


async def save_admin_record(
    user_id: int, permissions: dict[str, bool], limits: dict[str, int | None]
):
    def _save():
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """
                INSERT INTO admins (user_id, permissions, limits, created_at)
                VALUES (?, ?, ?, strftime('%s','now'))
                ON CONFLICT(user_id) DO UPDATE SET
                    permissions = excluded.permissions,
                    limits = excluded.limits
                """,
                (
                    int(user_id),
                    json.dumps(permissions, ensure_ascii=False),
                    json.dumps(limits, ensure_ascii=False),
                ),
            )
            conn.commit()

    await asyncio.to_thread(_save)


async def delete_admin_record(user_id: int):
    def _delete():
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("DELETE FROM admins WHERE user_id = ?", (int(user_id),))
            conn.commit()

    await asyncio.to_thread(_delete)


def parse_admin_options(
    parts: list[str],
) -> tuple[dict[str, bool], dict[str, int | None]]:
    permissions = dict(ADMIN_DEFAULT_PERMISSIONS)
    limits = {"grant_rbits": None, "grant_xpots": None}
    for part in parts:
        raw = str(part or "").strip()
        if "=" not in raw:
            continue
        key, value = raw.split("=", 1)
        key = key.strip().lower()
        value = value.strip()
        if key == "perms":
            permissions = {name: False for name in ADMIN_DEFAULT_PERMISSIONS}
            if value == "*":
                permissions = dict(ADMIN_DEFAULT_PERMISSIONS)
            else:
                for item in [x.strip().lower() for x in value.split(",") if x.strip()]:
                    if item in permissions:
                        permissions[item] = True
        elif key == "rbits_limit":
            parsed = parse_bet_input(value)
            limits["grant_rbits"] = None if parsed <= 0 else int(parsed)
        elif key == "xpots_limit":
            parsed = parse_bet_input(value)
            limits["grant_xpots"] = None if parsed <= 0 else int(parsed)
    return permissions, limits


def format_admin_permissions(permissions: dict[str, bool]) -> str:
    active = [name for name, enabled in permissions.items() if enabled]
    return ", ".join(active) if active else "нет"


def format_admin_limits(limits: dict[str, int | None]) -> str:
    rbits_limit = limits.get("grant_rbits")
    xpots_limit = limits.get("grant_xpots")
    return (
        f"rBits: {format_balance(rbits_limit) if rbits_limit else 'без лимита'} | "
        f"xPots: {format_balance(xpots_limit) if xpots_limit else 'без лимита'}"
    )


def build_admin_panel_markup(owner_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.money} Выдать rBits",
                    callback_data=f"admin_action:{owner_id}:grant_rbits",
                ),
                InlineKeyboardButton(
                    text=f"{E.diamond} Выдать xPots",
                    callback_data=f"admin_action:{owner_id}:grant_xpots",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.stop} Забанить",
                    callback_data=f"admin_action:{owner_id}:ban",
                ),
                InlineKeyboardButton(
                    text=f"{E.check_mark} Разбанить",
                    callback_data=f"admin_action:{owner_id}:unban",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.todo} Команды",
                    callback_data=f"admin_action:{owner_id}:commands",
                ),
                InlineKeyboardButton(
                    text=f"{E.people} Админы",
                    callback_data=f"admin_action:{owner_id}:admins",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.opened_folder} Логи",
                    callback_data=f"admin_action:{owner_id}:logs",
                )
            ],
        ]
    )


def build_admin_target_markup(
    owner_id: int, target_id: int, crashed=False
) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{E.money} Выдать rBits",
                callback_data=f"admin_target:{owner_id}:grant_rbits:{target_id}",
            ),
            InlineKeyboardButton(
                text=f"{E.diamond} Выдать xPots",
                callback_data=f"admin_target:{owner_id}:grant_xpots:{target_id}",
            ),
        ],
        [
            InlineKeyboardButton(
                text=f"{E.stop} Забанить",
                callback_data=f"admin_target:{owner_id}:ban:{target_id}",
            ),
            InlineKeyboardButton(
                text=f"{E.check_mark} Разбанить",
                callback_data=f"admin_target:{owner_id}:unban:{target_id}",
            ),
        ],
    ]
    if not crashed:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"↪️ Перейти в диалог", url=f"tg://user?id={target_id}"
                )
            ]
        )

    if int(owner_id) in SPECIAL_ADMINS:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{E.lightning} Выдать статус",
                    callback_data=f"admin_target:{owner_id}:grant_status:{target_id}",
                )
            ]
        )

    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_admin_status_markup(owner_id: int, target_id: int) -> InlineKeyboardMarkup:
    rows = []
    for status_id, status_title in enumerate(STATUSES):
        rows.append(
            [
                InlineKeyboardButton(
                    text=status_title,
                    callback_data=f"admin_status:{owner_id}:{target_id}:{status_id}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=f"{E.back} Назад",
                callback_data=f"admin_back:{owner_id}:{target_id}",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_status_title(status_id: int) -> str:
    if 0 <= int(status_id) < len(STATUSES):
        return STATUSES[int(status_id)]
    return STATUSES[0]


def format_limit_button_value(value: int | None, suffix: str) -> str:
    if value is None:
        return f"без лимита {suffix}"
    return f"{format_balance(value)} {suffix}"


def build_admin_setup_text(
    target_id: int, permissions: dict[str, bool], limits: dict[str, int | None]
) -> str:
    return (
        f"{E.settings} <b>Настройка администратора</b>\n{gline()}\n"
        f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
        f"{E.todo} <b>Активные права:</b> {format_admin_permissions(permissions)}\n"
        f"{E.money} <b>Лимиты:</b> {format_admin_limits(limits)}\n\n"
        f"<blockquote>{E.info} Нажимай по кнопкам ниже: права включаются и выключаются, лимиты листаются по готовым значениям.</blockquote>"
    )


def build_admin_setup_markup(
    owner_id: int,
    target_id: int,
    permissions: dict[str, bool],
    limits: dict[str, int | None],
) -> InlineKeyboardMarkup:
    rows = []
    labels = {
        "panel": "Панель",
        "get": "/get",
        "grant_rbits": "Выдача rBits",
        "grant_xpots": "Выдача xPots",
        "ban": "Баны",
        "unban": "Разбаны",
        "gdata": "/gdata",
        "restore": "/restore",
    }
    permission_keys = list(ADMIN_DEFAULT_PERMISSIONS.keys())
    for index in range(0, len(permission_keys), 2):
        row = []
        for key in permission_keys[index : index + 2]:
            enabled = bool(permissions.get(key, False))
            prefix = E.yes if enabled else E.no
            row.append(
                InlineKeyboardButton(
                    text=f"{prefix} {labels[key]}",
                    callback_data=f"admin_setup:{owner_id}:toggle:{target_id}:{key}",
                )
            )
        rows.append(row)
    rows.append(
        [
            InlineKeyboardButton(
                text=f"{E.money} rBits: {format_limit_button_value(limits.get('grant_rbits'), 'rBits')}",
                callback_data=f"admin_setup:{owner_id}:limit:{target_id}:grant_rbits",
            )
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text=f"{E.diamond} xPots: {format_limit_button_value(limits.get('grant_xpots'), 'xPots')}",
                callback_data=f"admin_setup:{owner_id}:limit:{target_id}:grant_xpots",
            )
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text=f"{E.check_mark} Сохранить",
                callback_data=f"admin_setup:{owner_id}:save:{target_id}:ok",
            ),
            InlineKeyboardButton(
                text=f"{E.no} Отмена",
                callback_data=f"admin_setup:{owner_id}:cancel:{target_id}:no",
            ),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_gdata_zip(zip_path: str):
    root = Path.cwd()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for item in root.rglob("*"):
            rel = item.relative_to(root)
            if any(part in GDATA_SKIP_DIRS for part in rel.parts):
                continue
            if item.name in GDATA_SKIP_NAMES:
                continue
            if item.is_file():
                archive.write(item, rel.as_posix())


def restore_gdata_zip(zip_path: str) -> list[str]:
    restored = []
    root = Path.cwd()
    with zipfile.ZipFile(zip_path, "r") as archive:
        for member in archive.infolist():
            rel = Path(member.filename)
            if member.is_dir():
                continue
            if ".." in rel.parts:
                continue
            if any(part in GDATA_SKIP_DIRS for part in rel.parts):
                continue
            if rel.name in GDATA_SKIP_NAMES:
                continue
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member, "r") as src, open(target, "wb") as dst:
                dst.write(src.read())
            restored.append(rel.as_posix())
    return restored


def _ensure_checks_table_schema(cursor):
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS checks (
            code TEXT PRIMARY KEY,
            creator_id TEXT NOT NULL,
            per_user REAL NOT NULL,
            remaining INTEGER NOT NULL,
            claimed TEXT DEFAULT '[]',
            password TEXT DEFAULT NULL,
            created_at INTEGER DEFAULT 0,
            total_count INTEGER DEFAULT 0
        )
        """
    )
    cursor.execute("PRAGMA table_info(checks)")
    cols = {str(row[1] or "").strip() for row in cursor.fetchall()}
    if "password" not in cols:
        cursor.execute("ALTER TABLE checks ADD COLUMN password TEXT DEFAULT NULL")
    if "created_at" not in cols:
        cursor.execute("ALTER TABLE checks ADD COLUMN created_at INTEGER DEFAULT 0")
    if "total_count" not in cols:
        cursor.execute("ALTER TABLE checks ADD COLUMN total_count INTEGER DEFAULT 0")


def load_check(code: str) -> dict:
    code = str(code)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        _ensure_checks_table_schema(cursor)
        cursor.execute("SELECT * FROM checks WHERE code = ?", (code,))
        row = cursor.fetchone()
        if not row:
            return {}

        data = dict(row)
        try:
            data["claimed"] = json.loads(data.get("claimed", "[]"))
        except Exception:
            data["claimed"] = []
        data["claimed"] = [str(item) for item in data.get("claimed", [])]
        data["remaining"] = int(data.get("remaining", 0) or 0)
        total_count = int(data.get("total_count", 0) or 0)
        if total_count <= 0:
            total_count = max(0, data["remaining"] + len(data["claimed"]))
        data["total_count"] = total_count
        data["created_at"] = int(data.get("created_at", 0) or 0)
        return data


def save_check(code: str, data: dict):
    code = str(code)
    claimed_json = json.dumps(data.get("claimed", []), ensure_ascii=False)
    created_at = int(data.get("created_at", 0) or 0) or int(datetime.now().timestamp())
    total_count = int(data.get("total_count", 0) or 0)
    if total_count <= 0:
        total_count = max(
            0, int(data.get("remaining", 0) or 0) + len(data.get("claimed", []))
        )

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        _ensure_checks_table_schema(cursor)
        cursor.execute(
            """
            INSERT INTO checks (code, creator_id, per_user, remaining, claimed, password, created_at, total_count)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET
                creator_id = excluded.creator_id,
                per_user = excluded.per_user,
                remaining = excluded.remaining,
                claimed = excluded.claimed,
                password = excluded.password,
                created_at = excluded.created_at,
                total_count = excluded.total_count
            """,
            (
                code,
                str(data["creator_id"]),
                float(data["per_user"]),
                int(data["remaining"]),
                claimed_json,
                data.get("password"),
                created_at,
                total_count,
            ),
        )
        conn.commit()


def delete_check(code: str):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM checks WHERE code = ?", (str(code),))
        conn.commit()


def list_checks_by_creator(user_id: int) -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        _ensure_checks_table_schema(cursor)
        cursor.execute(
            "SELECT * FROM checks WHERE creator_id = ? ORDER BY created_at DESC, code DESC",
            (str(user_id),),
        )
        rows = cursor.fetchall()
    return [load_check(row["code"]) for row in rows]


def build_check_link(code: str) -> str:
    return f"https://t.me/{BOT_USERNAME}?start=check_{code}"


def new_check_code() -> str:
    while True:
        code = "".join(
            secrets.choice(CHECK_CODE_ALPHABET) for _ in range(CHECK_CODE_LENGTH)
        )
        if not load_check(code):
            return code


def build_check_claim_markup(code: str, user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.money} Получить",
                    callback_data=f"claim_check:{code}:{user_id}",
                )
            ]
        ]
    )


def format_check_text(check: dict) -> str:
    used_count = len(check.get("claimed", []))
    return (
        f"{E.bill} <b>Чек на {format_balance(check['per_user'])} rBits</b>\n{gline()}\n"
        f"{E.people} <b>Активаций:</b> {used_count}/{check['total_count']}\n"
        f"{E.in_in} <b>Осталось:</b> {check['remaining']}\n"
        f"{E.link} <b>Ссылка:</b>\n<code>{build_check_link(check['code'])}</code>"
    )


def load_promo(name: str) -> dict:
    promo_name = str(name or "").strip().lower()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            "SELECT name, reward, claimed, remaining_activations FROM promos WHERE lower(name) = ?",
            (promo_name,),
        )
        row = cursor.fetchone()
        if not row:
            return {}

        data = dict(row)
        try:
            data["claimed"] = json.loads(data.get("claimed", "[]"))
        except Exception:
            data["claimed"] = []
        data["claimed"] = [str(item) for item in data.get("claimed", [])]
        data["remaining_activations"] = int(data.get("remaining_activations", 0) or 0)
        data["reward"] = int(float(data.get("reward", 0) or 0))
        return data


def save_promo(name: str, data: dict):
    claimed_json = json.dumps(data.get("claimed", []), ensure_ascii=False)
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO promos (name, reward, claimed, remaining_activations)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                reward = excluded.reward,
                claimed = excluded.claimed,
                remaining_activations = excluded.remaining_activations
            """,
            (
                str(data.get("name") or name).strip(),
                int(data.get("reward", 0) or 0),
                claimed_json,
                int(data.get("remaining_activations", 0) or 0),
            ),
        )
        conn.commit()


def build_promo_channel_text(name: str, activations: int, crossed: bool = False) -> str:
    activations_text = f"{int(activations)} активаций"
    if crossed:
        activations_text = f"<s>{activations_text}</s>"
    return (
        '<tg-emoji emoji-id="5278467510604160626">💰</tg-emoji> <b>ПРОМОКОД</b> '
        '<tg-emoji emoji-id="5278467510604160626">💰</tg-emoji>\n\n'
        f"<blockquote><code>Промо {escape(name)}</code></blockquote>\n\n"
        f"{activations_text}\n"
    )


def load_all_profiles() -> list[tuple[str, dict]]:
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM json_data")
        rows = cursor.fetchall()

    profiles = []
    for key, value in rows:
        key = str(key)
        if not key.isdigit():
            continue
        try:
            data = json.loads(value)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        profiles.append((str(key), data))
    return profiles


async def sync_leader_statuses():
    profiles = load_all_profiles()
    if not profiles:
        return

    top_rbits_uid = None
    top_donate_uid = None
    top_rbits_value = None
    top_donate_value = None

    for uid, data in profiles:
        rbits = int(float(data.get("rbits", 0) or 0))
        donated = Decimal(str(data.get("total_donated", 0) or 0))
        if top_rbits_value is None or rbits > top_rbits_value:
            top_rbits_uid = str(uid)
            top_rbits_value = rbits
        if top_donate_value is None or donated > top_donate_value:
            top_donate_uid = str(uid)
            top_donate_value = donated

    for uid, data in profiles:
        desired_status = 0
        if str(uid) == str(top_rbits_uid):
            desired_status = 1
        if str(uid) == str(top_donate_uid):
            desired_status = 2
        current_status = int(data.get("status", 0) or 0)
        if current_status == desired_status:
            continue
        data["status"] = desired_status
        await save_data(str(uid), data)


def build_referral_link(user_id: int) -> str:
    return f"https://t.me/{BOT_USERNAME}?start=ref_{user_id}"


def build_donate_menu_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.diamond} Купить xPots",
                    callback_data="donate_buy",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.fire} Топ донатеров",
                    callback_data="donate_top",
                )
            ],
        ]
    )


def build_donate_buy_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="50 xPots", callback_data="donate_buy:50:50"),
                InlineKeyboardButton(
                    text="100 xPots", callback_data="donate_buy:100:100"
                ),
                InlineKeyboardButton(
                    text="250 xPots", callback_data="donate_buy:250:250"
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.fire} 1000 xPots за 500 {E.star}",
                    callback_data="donate_buy:1000:500",
                ),
                InlineKeyboardButton(
                    text=f"{E.lightning} 3000 xPots за 1000 {E.star}",
                    callback_data="donate_buy:3000:1000",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.diamond} 20000 xPots за 5000 {E.star}",
                    callback_data="donate_buy:20000:5000",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.pencil} Своя сумма",
                    callback_data="donate_custom_hint",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data="donate_menu",
                )
            ],
        ]
    )


def build_donate_menu_text() -> str:
    return (
        f"{E.bags} <b>Раздел доната</b>\n{gline()}\n"
        f"{E.star} <b>Курс:</b> 1 {E.star} = 1 xPots\n"
        f"{E.money} <b>Ориентир:</b> 1 xPots ≈ 3500 rBits\n\n"
        f"{E.diamond} <b>Готовые наборы:</b>\n"
        f"50 {E.star} = 50 xPots\n"
        f"100 {E.star} = 100 xPots\n"
        f"250 {E.star} = 250 xPots\n"
        f"500 {E.star} = 1000 xPots\n"
        f"1000 {E.star} = 3000 xPots\n"
        f"5000 {E.star} = 20000 xPots\n\n"
        f"<blockquote>{E.heart} Поддержка проекта помогает развивать бота и быстрее выпускать новые режимы.</blockquote>"
    )


async def show_donate_menu(message: Message):
    multiplier = await get_donate_multiplier()
    await message.answer(
        build_donate_menu_text(multiplier),
        reply_markup=build_donate_menu_markup(),
        disable_web_page_preview=True,
    )


async def send_donate_invoice(user_id: int, xpots_amount: int, stars_price: int):
    prices = [LabeledPrice(label=f"{xpots_amount} xPots", amount=int(stars_price))]
    await bot.send_invoice(
        chat_id=user_id,
        title="Покупка xPots",
        description=f"{xpots_amount} xPots за {stars_price} {E.star}",
        payload=f"donate:{xpots_amount}:{stars_price}",
        provider_token="",
        currency="XTR",
        prices=prices,
        start_parameter="donate",
    )


async def get_top_donators(limit: int = 10) -> str:
    await sync_leader_statuses()
    profiles = load_all_profiles()
    players = []
    for uid, data in profiles:
        donated = float(data.get("total_donated", 0) or 0)
        if donated > 0:
            players.append((uid, donated))

    players.sort(key=lambda item: item[1], reverse=True)
    top = players[: max(1, int(limit))]
    if not top:
        return f"{E.fire} <b>Топ донатеров пока пуст.</b>"

    lines = [
        f"{E.fire} <b>Топ донатеров</b>",
        gline(),
    ]
    for index, (uid, donated) in enumerate(top, 1):
        try:
            chat = await bot.get_chat(int(uid))
            first_name = getattr(chat, "first_name", None) or f"ID {uid}"
        except Exception:
            first_name = f"ID {uid}"
        lines.append(
            f"<b>{index}.</b> {await gsname(first_name, int(uid))} — <code>{format_balance(donated)} ⭐</code>"
        )
    return "\n".join(lines)


def format_usd_amount(amount: Decimal) -> str:
    return format(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


async def get_donate_multiplier() -> int:
    data = await load_existing_data(DONATE_MULTIPLIER_KEY)
    if not isinstance(data, dict):
        return 1
    try:
        multiplier = int(data.get("multiplier", 1) or 1)
    except Exception:
        return 1
    return multiplier if multiplier in {1, 2, 3, 4} else 1


async def set_donate_multiplier(multiplier: int) -> int:
    value = int(multiplier)
    if value not in {1, 2, 3, 4}:
        value = 1
    await save_data(
        DONATE_MULTIPLIER_KEY,
        {"multiplier": value, "updated_at": int(time.time())},
    )
    return value


def build_donate_promo_line(multiplier: int) -> str:
    if int(multiplier) <= 1:
        return ""
    return (
        f"{E.fire} <b>Акция:</b> на все донаты сейчас действует x{int(multiplier)} на xPots\n"
        f"{E.sparkles} <b>Бонус:</b> любой пакет начисляется в {int(multiplier)} раза больше\n\n"
    )


def calculate_donate_usd(xpots_amount: int) -> Decimal:
    return (Decimal(int(xpots_amount)) * DONATE_USD_PER_XPOT).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def build_donate_buy_markup(multiplier: int = 1) -> InlineKeyboardMarkup:
    def pack_label(amount: int, usd_label: str, prefix: str = "") -> str:
        credited = int(amount) * int(multiplier)
        if int(multiplier) > 1:
            return f"{prefix}{amount} → {credited} xPots • {usd_label}"
        return f"{prefix}{amount} xPots • {usd_label}"

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=pack_label(50, "$1"), callback_data="donate_buy:50"
                ),
                InlineKeyboardButton(
                    text=pack_label(100, "$2"), callback_data="donate_buy:100"
                ),
                InlineKeyboardButton(
                    text=pack_label(250, "$5"), callback_data="donate_buy:250"
                ),
            ],
            [
                InlineKeyboardButton(
                    text=pack_label(1000, "$20", f"{E.fire} "),
                    callback_data="donate_buy:1000",
                ),
                InlineKeyboardButton(
                    text=pack_label(3000, "$60", f"{E.lightning} "),
                    callback_data="donate_buy:3000",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=pack_label(20000, "$400", f"{E.diamond} "),
                    callback_data="donate_buy:20000",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.gift} Своя сумма",
                    callback_data="donate_custom_hint",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.right_side} Назад",
                    callback_data="donate_menu",
                )
            ],
        ]
    )


def build_donate_menu_text(multiplier: int = 1) -> str:
    return (
        f"{E.bags} <b>Раздел доната</b>\n{gline()}\n"
        f"{E.bill} <b>Способ оплаты:</b> Crypto Pay ({html.link('@CryptoBot', 'https://t.me/CryptoBot')})\n"
        f"{E.money} <b>Курс:</b> 1$ = {DONATE_XPOTS_PER_USD} xPots\n"
        f"{E.money} <b>Ориентир:</b> 1 xPots ≈ 3500 rBits\n\n"
        f"{build_donate_promo_line(multiplier)}"
        f"{E.diamond} <b>Готовые наборы:</b>\n"
        f"$1 = {50 * int(multiplier)} xPots\n"
        f"$2 = {100 * int(multiplier)} xPots\n"
        f"$5 = {250 * int(multiplier)} xPots\n"
        f"$20 = {1000 * int(multiplier)} xPots\n"
        f"$60 = {3000 * int(multiplier)} xPots\n"
        f"$400 = {20000 * int(multiplier)} xPots\n\n"
        f"<blockquote>{E.heart} Поддержка проекта помогает развивать бота и быстрее выпускать новые режимы.</blockquote>"
    )


def build_donate_invoice_markup(
    invoice_url: str, invoice_id: int, xpots_amount: int
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.bill} Оплатить через CryptoBot",
                    url=invoice_url,
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.check_mark} Проверить оплату",
                    callback_data=f"donate_check:{invoice_id}:{xpots_amount}",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.right_side} К пакетам",
                    callback_data="donate_buy",
                )
            ],
        ]
    )


def cryptopay_request(method: str, **payload) -> dict:
    response = requests.post(
        f"{CRYPTOPAY_API_URL}/{method}",
        headers={"Crypto-Pay-API-Token": CRYPTOPAY_API_TOKEN},
        json=payload,
        timeout=15,
    )
    response.raise_for_status()
    result = response.json()
    if not result.get("ok"):
        raise RuntimeError(result.get("error") or "CRYPTOPAY_REQUEST_FAILED")
    return result.get("result") or {}


async def create_donate_invoice(
    user_id: int, xpots_amount: int, multiplier: int
) -> dict:
    usd_amount = calculate_donate_usd(xpots_amount)
    credited_xpots = int(xpots_amount) * int(multiplier)
    return await asyncio.to_thread(
        cryptopay_request,
        "createInvoice",
        currency_type="fiat",
        fiat="USD",
        amount=format_usd_amount(usd_amount),
        description=f"{credited_xpots} xPots для @{BOT_USERNAME}",
        payload=f"donate:{user_id}:{int(xpots_amount)}:{int(multiplier)}",
        paid_btn_name="openBot",
        paid_btn_url=f"https://t.me/{BOT_USERNAME}",
        allow_comments=False,
        allow_anonymous=False,
        expires_in=3600,
    )


async def get_donate_invoice(invoice_id: int) -> dict | None:
    result = await asyncio.to_thread(
        cryptopay_request,
        "getInvoices",
        invoice_ids=str(invoice_id),
    )
    items = result if isinstance(result, list) else result.get("items", [])
    if not items:
        return None
    return items[0]


def parse_donate_invoice_payload(payload: str) -> tuple[int, int, int] | None:
    parts = str(payload or "").split(":")
    if len(parts) != 4 or parts[0] != "donate":
        return None
    try:
        user_id = int(parts[1])
        base_xpots = int(parts[2])
        multiplier = int(parts[3])
    except Exception:
        return None
    if base_xpots <= 0 or multiplier not in {1, 2, 3, 4}:
        return None
    return user_id, base_xpots, multiplier


async def create_unban_invoice(user_id: int) -> dict:
    return await asyncio.to_thread(
        cryptopay_request,
        "createInvoice",
        currency_type="fiat",
        fiat="USD",
        amount=format_usd_amount(UNBAN_USD_PRICE),
        description=f"Разбан для @{BOT_USERNAME}",
        payload=f"unban:{int(user_id)}",
        paid_btn_name="openBot",
        paid_btn_url=f"https://t.me/{BOT_USERNAME}",
        allow_comments=False,
        allow_anonymous=False,
        expires_in=3600,
    )


def parse_unban_invoice_payload(payload: str) -> int | None:
    parts = str(payload or "").split(":")
    if len(parts) != 2 or parts[0] != "unban":
        return None
    try:
        return int(parts[1])
    except Exception:
        return None


def build_unban_invoice_markup(
    invoice_url: str, invoice_id: int
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.bill} Оплатить через CryptoBot",
                    url=invoice_url,
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.check_mark} Проверить оплату",
                    callback_data=f"unban_check:{invoice_id}",
                )
            ],
        ]
    )


async def send_unban_invoice(message: Message):
    invoice = await create_unban_invoice(message.from_user.id)
    invoice_url = invoice.get("bot_invoice_url") or invoice.get("pay_url")
    if not invoice_url:
        raise RuntimeError("CRYPTOPAY_URL_MISSING")
    await message.answer(
        f"{E.bill} <b>Счёт на разбан создан.</b>\n{gline()}\n"
        f"{E.money} <b>К оплате:</b> ${format_usd_amount(UNBAN_USD_PRICE)}\n"
        f"{E.waiting} <b>Статус:</b> ожидает оплату\n"
        f"<blockquote>{E.info} После оплаты нажми кнопку проверки ниже.</blockquote>",
        reply_markup=build_unban_invoice_markup(
            invoice_url, int(invoice["invoice_id"])
        ),
        disable_web_page_preview=True,
    )


async def send_donate_invoice(message: Message, xpots_amount: int):
    multiplier = await get_donate_multiplier()
    credited_xpots = int(xpots_amount) * int(multiplier)
    invoice = await create_donate_invoice(
        message.from_user.id, xpots_amount, multiplier
    )
    usd_amount = calculate_donate_usd(xpots_amount)
    invoice_url = invoice.get("bot_invoice_url") or invoice.get("pay_url")
    if not invoice_url:
        raise RuntimeError("CRYPTOPAY_URL_MISSING")
    await message.answer(
        f"{E.bill} <b>Счёт на {format_balance(credited_xpots)} xPots создан.</b>\n{gline()}\n"
        f"{E.money} <b>К оплате:</b> ${format_usd_amount(usd_amount)}\n"
        f"{E.waiting} <b>Статус:</b> ожидает оплату\n"
        f"{build_donate_promo_line(multiplier)}"
        f"<blockquote>{E.info} После оплаты нажми кнопку проверки ниже.</blockquote>",
        reply_markup=build_donate_invoice_markup(
            invoice_url, int(invoice["invoice_id"]), credited_xpots
        ),
        disable_web_page_preview=True,
    )


async def get_top_donators(limit: int = 10) -> str:
    profiles = load_all_profiles()
    players = []
    for uid, data in profiles:
        donated = float(data.get("total_donated", 0) or 0)
        if donated > 0:
            players.append((uid, donated))

    players.sort(key=lambda item: item[1], reverse=True)
    top = players[: max(1, int(limit))]
    if not top:
        return f"{E.fire} <b>Топ донатеров пока пуст.</b>"

    lines = [
        f"{E.fire} <b>Топ донатеров</b>",
        gline(),
    ]
    for index, (uid, donated) in enumerate(top, 1):
        try:
            chat = await bot.get_chat(int(uid))
            first_name = getattr(chat, "first_name", None) or f"ID {uid}"
        except Exception:
            first_name = f"ID {uid}"
        lines.append(
            f"<b>{index}.</b> {await gsname(first_name, int(uid))} — <code>${format_usd_amount(Decimal(str(donated)))}</code>"
        )
    return "\n".join(lines)


def build_lottery_markup(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📦",
                    callback_data=f"lottery_choose:0:{user_id}",
                ),
                InlineKeyboardButton(
                    text="📦",
                    callback_data=f"lottery_choose:1:{user_id}",
                ),
                InlineKeyboardButton(
                    text="📦",
                    callback_data=f"lottery_choose:2:{user_id}",
                ),
            ]
        ]
    )


def lottery_cache_key(chat_id: int, message_id: int) -> str:
    return f"{chat_id}:{message_id}"


def get_lottery_wait_text(now: datetime, last_lottery: str | None) -> str:
    if not last_lottery:
        return ""
    try:
        last_time = datetime.fromisoformat(last_lottery)
    except Exception:
        return ""

    if now - last_time >= LOTTERY_COOLDOWN:
        return ""

    remaining = LOTTERY_COOLDOWN - (now - last_time)
    total_minutes = int(remaining.total_seconds() // 60)
    hours = total_minutes // 60
    minutes = total_minutes % 60
    return f"{hours}С‡ {minutes}Рј"


def get_tower_lock(user_id: str) -> asyncio.Lock:
    lock = TOWER_LOCKS.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        TOWER_LOCKS[user_id] = lock
    return lock


def compute_tower_multiplier(
    level: int,
    mines: int,
    house_edge: float = 0.97,
    max_mult: float = 10000.0,
    cells: int = 5,
) -> float:
    mines = max(1, min(cells - 1, int(mines)))
    level = max(1, int(level))
    p_single = (cells - mines) / float(cells)
    fair = 1.0 / (p_single**level) if p_single > 0 else max_mult
    mult = fair * house_edge
    if mult > max_mult:
        mult = max_mult
    return round(mult, 2)


def build_tower_keyboard(user_id: int, tower: dict) -> InlineKeyboardMarkup:
    level = int(tower.get("level", 0) or 0)
    selected = list(tower.get("selected", []))
    bombs = tower.get("bombs", [])
    state = str(tower.get("state", "playing"))
    lost = bool(tower.get("lost", False))
    reveal_full = lost or state in {"collected", "won"}

    rows = []
    last_row = len(bombs) - 1 if reveal_full else level
    for row_index in range(last_row, -1, -1):
        row_buttons = []
        row_bombs = bombs[row_index] if row_index < len(bombs) else [0, 0, 0, 0, 0]
        choice = selected[row_index] if row_index < len(selected) else None
        for col in range(5):
            if reveal_full:
                if row_bombs[col] == 1 and choice == col and lost:
                    emoji = f"{E.boom}"
                elif row_bombs[col] == 1:
                    emoji = f"{E.bomb}"
                elif choice == col:
                    emoji = f"{E.money}"
                else:
                    emoji = f"{E.box}"
                callback_data = "tower_noop"
            elif row_index == level:
                emoji = f"{E.question}"
                callback_data = f"tower:{user_id}:choose:{col}"
            else:
                emoji = f"{E.money}" if choice == col else f"{E.question}"
                callback_data = "tower_noop"
            row_buttons.append(
                InlineKeyboardButton(text=emoji, callback_data=callback_data)
            )
        rows.append(row_buttons)

    if not reveal_full:
        if level == 0:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"{E.no} Отмена",
                        callback_data=f"tower:{user_id}:cancel",
                    )
                ]
            )
        else:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"{E.flying_money} Забрать",
                        callback_data=f"tower:{user_id}:collect",
                    )
                ]
            )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def create_tower_game(user_id: str, bet: int, mines: int) -> dict:
    bombs = []
    mines = max(1, min(4, int(mines)))
    for _ in range(TOWER_ROWS):
        row = [0] * 5
        for index in random.sample(range(5), mines):
            row[index] = 1
        bombs.append(row)

    tower = {
        "bet": int(bet),
        "mines": mines,
        "level": 0,
        "bombs": bombs,
        "selected": [],
        "lost": False,
        "state": "playing",
    }
    touch_game(tower)
    data = await load_data(user_id)
    data["tower"] = tower
    await save_data(user_id, data)
    return tower


def build_tower_status_text(name_link: str, tower: dict) -> str:
    level = int(tower.get("level", 0) or 0)
    bet = int(tower.get("bet", 0) or 0)
    mines = int(tower.get("mines", 1) or 1)
    next_level = level + 1
    mult = compute_tower_multiplier(next_level, mines)
    possible_win = round(bet * mult)
    return (
        f"{E.gamepad} <b>{name_link}, игра «Башня» идёт.</b>\n{gline()}\n"
        f"{E.up_trend} <b>Этаж:</b> {next_level}/{TOWER_ROWS}\n"
        f"{E.bill} <b>Ставка:</b> {format_balance(bet)} rBits\n"
        f"{E.bomb} <b>Мин в ряду:</b> {mines}\n"
        f"{E.fire} <b>Текущий множитель:</b> x{mult}\n"
        f"{E.money} <b>Если забрать сейчас:</b> {format_balance(possible_win)} rBits"
    )


def get_gold_lock(user_id: str) -> asyncio.Lock:
    lock = GOLD_LOCKS.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        GOLD_LOCKS[user_id] = lock
    return lock


def build_gold_keyboard(user_id: int, level: int) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{E.question}",
                callback_data=f"gold:{user_id}:choose:0",
            ),
            InlineKeyboardButton(
                text=f"{E.question}",
                callback_data=f"gold:{user_id}:choose:1",
            ),
        ]
    ]
    if level == 0:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{E.no} Отмена",
                    callback_data=f"gold:{user_id}:cancel",
                )
            ]
        )
    else:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{E.money} Забрать",
                    callback_data=f"gold:{user_id}:collect",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def render_gold_board(game: dict, reveal: bool = False) -> str:
    stake = int(game.get("stake", 0) or 0)
    path = list(game.get("path", []))
    bad_cells = list(game.get("bad_cells", []))
    level = int(game.get("current_level", 0) or 0)
    rows = []

    for index in reversed(range(len(GOLD_MULTIPLIERS))):
        multiplier = GOLD_MULTIPLIERS[index]
        value = format_balance(int(round(stake * multiplier)))
        left = f"{E.question}"
        right = f"{E.question}"

        if index < len(path):
            picked = path[index]
            bad = bad_cells[index]
            if reveal:
                left = (
                    f"{E.boom}"
                    if bad == 0 and picked == 0
                    else (f"{E.bomb}" if bad == 0 else f"{E.money}")
                )
                right = (
                    f"{E.boom}"
                    if bad == 1 and picked == 1
                    else (f"{E.bomb}" if bad == 1 else f"{E.money}")
                )
            else:
                left = f"{E.money}" if picked == 0 else f"{E.question}"
                right = f"{E.money}" if picked == 1 else f"{E.question}"
        elif reveal:
            bad = bad_cells[index]
            left = f"{E.bomb}" if bad == 0 else f"{E.money}"
            right = f"{E.bomb}" if bad == 1 else f"{E.money}"

        marker = ""
        rows.append(f"{marker}|{left}|{right}| <b>{value} rBits ({multiplier}x)</b>")

    return "\n".join(rows)


async def render_gold_game_text(user_id: int, game: dict) -> str:
    level = int(game.get("current_level", 0) or 0)
    stake = int(game.get("stake", 0) or 0)
    current_multiplier = GOLD_MULTIPLIERS[level - 1] if level > 0 else 0
    next_multiplier = GOLD_MULTIPLIERS[level]
    current_amount = int(round(stake * current_multiplier)) if current_multiplier else 0
    next_amount = int(round(stake * next_multiplier))
    return (
        f"{E.money} <b>{await gsname((await bot.get_chat(user_id)).first_name, user_id)}, выбери сторону.</b>\n{gline()}\n"
        f"{E.bill} <b>Ставка:</b> {format_balance(stake)} rBits\n"
        f"{E.money} <b>Сейчас можно забрать:</b> {format_balance(current_amount)} rBits ({current_multiplier}x)\n"
        f"{E.lightning} <b>Следующий уровень:</b> {format_balance(next_amount)} rBits ({next_multiplier}x)\n\n"
        f"{render_gold_board(game)}"
    )


async def render_gold_result_text(
    user_id: int, game: dict, status: str, amount: int = 0
) -> str:
    name_link = await gsname((await bot.get_chat(user_id)).first_name, user_id)
    if status == "lost":
        head = f"{E.boom} <b>{name_link}, ты проиграл в золоте.</b>"
    elif status == "collected":
        head = (
            f"{E.moneeeey} <b>{name_link}, ты вовремя забрал награду.</b>\n"
            f"{E.money} <b>Начислено:</b> {format_balance(amount)} rBits"
        )
    else:
        head = (
            f"{E.tada} <b>{name_link}, ты прошёл золото до конца.</b>\n"
            f"{E.money} <b>Выигрыш:</b> {format_balance(amount)} rBits"
        )
    return f"{head}\n{gline()}\n{render_gold_board(game, reveal=True)}"


def get_diamond_lock(user_id: str) -> asyncio.Lock:
    lock = DIAMOND_LOCKS.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        DIAMOND_LOCKS[user_id] = lock
    return lock


def calc_diamond_next_multiplier(state: dict) -> float:
    level = int(state.get("level", 0) or 0)
    bombs = state.get("bombs", [])
    if level < 0 or level >= len(bombs):
        return 0.0
    row = bombs[level]
    mines_in_row = sum(1 for item in row if int(item) == 1)
    safe_cells = len(row) - mines_in_row
    if safe_cells <= 0:
        return 0.0
    return round((1.0 / (safe_cells / len(row))) * DIAMOND_HOUSE_EDGE, 6)


def diamond_total_multiplier(state: dict) -> float:
    total = 1.0
    for item in state.get("multipliers_history", []):
        total *= float(item)
    return round(total, 6)


def new_diamond_game_id() -> str:
    while True:
        game_id = secrets.token_hex(4)
        if game_id not in DIAMOND_GAMES:
            return game_id


async def start_diamonds_game(user_id: str, bet: int, mines_amount: int = 1) -> str:
    mines_amount = max(1, min(2, int(mines_amount)))
    bombs = []
    for _ in range(DIAMOND_ROWS):
        row = [0] * DIAMOND_COLUMNS
        for position in random.sample(range(DIAMOND_COLUMNS), mines_amount):
            row[position] = 1
        bombs.append(row)

    game_id = new_diamond_game_id()
    DIAMOND_GAMES[game_id] = {
        "game_id": game_id,
        "uid": str(user_id),
        "bet": int(bet),
        "mines_amount": mines_amount,
        "level": 0,
        "bombs": bombs,
        "selected": [],
        "lost": False,
        "state": "playing",
        "multipliers_history": [],
    }
    touch_game(DIAMOND_GAMES[game_id])
    return game_id


def get_diamond_state(game_id: str) -> dict | None:
    return DIAMOND_GAMES.get(game_id)


def cleanup_diamond_game(game_id: str):
    DIAMOND_GAMES.pop(game_id, None)


def build_diamonds_keyboard(game_id: str) -> InlineKeyboardMarkup:
    state = get_diamond_state(game_id)
    if not state:
        return InlineKeyboardMarkup(inline_keyboard=[])

    level = int(state.get("level", 0) or 0)
    selected = state.get("selected", [])
    rows = []
    start_prev = max(0, level - DIAMOND_SHOW_PREV_ROWS)
    for row_index in range(start_prev, level):
        choice = selected[row_index] if row_index < len(selected) else None
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{E.diamond}" if choice == col else f"{E.question}",
                    callback_data="diam_noop",
                )
                for col in range(DIAMOND_COLUMNS)
            ]
        )

    rows.append(
        [
            InlineKeyboardButton(
                text=f"{E.question}",
                callback_data=f"diam_choose:{game_id}:{col}",
            )
            for col in range(DIAMOND_COLUMNS)
        ]
    )
    if level == 0:
        rows.append(
            [
                InlineKeyboardButton(
                    text="❌ Отмена",
                    callback_data=f"diam_cancel:{game_id}",
                )
            ]
        )
    else:
        rows.append(
            [
                InlineKeyboardButton(
                    text="💸 Забрать",
                    callback_data=f"diam_collect:{game_id}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_final_diamonds_keyboard(game_id: str) -> InlineKeyboardMarkup:
    state = get_diamond_state(game_id)
    if not state:
        return InlineKeyboardMarkup(inline_keyboard=[])

    bombs = state.get("bombs", [])
    selected = state.get("selected", [])
    rows = []
    visible_indexes = list(range(len(selected)))[-DIAMOND_FINAL_VISIBLE_ROWS:]
    for row_index in visible_indexes:
        row_buttons = []
        choice = selected[row_index] if row_index < len(selected) else None
        for col in range(DIAMOND_COLUMNS):
            is_mine = bombs[row_index][col] == 1
            if is_mine and choice == col and state.get("lost"):
                emoji = f"{E.boom}"
            elif is_mine:
                emoji = f"{E.bomb}"
            elif choice == col:
                emoji = f"{E.diamond}"
            else:
                emoji = f"{E.money}"
            row_buttons.append(
                InlineKeyboardButton(text=emoji, callback_data="diam_noop")
            )
        rows.append(row_buttons)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_mines_lock(user_id: str) -> asyncio.Lock:
    lock = MINES_LOCKS.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        MINES_LOCKS[user_id] = lock
    return lock


def get_mines_multipliers(mines_count: int, house_edge: float = 1.0) -> list[float]:
    cells = 25
    safe_cells = cells - int(mines_count)
    multipliers = [round(1.0 * house_edge, 4)]
    survive_probability = 1.0
    for opened in range(1, safe_cells + 1):
        step_probability = (safe_cells - (opened - 1)) / float(cells - (opened - 1))
        survive_probability *= step_probability
        multipliers.append(round((1.0 / survive_probability) * house_edge, 4))
    return multipliers


def get_multipliers_for_mines_count(
    mines_count: int, house_edge: float = 1.0
) -> list[float]:
    return get_mines_multipliers(mines_count, house_edge)


def new_mines_game_id() -> str:
    while True:
        game_id = secrets.token_hex(6)
        if game_id not in MINES_GAMES:
            return game_id


def build_mines_keyboard(game_id: str) -> InlineKeyboardMarkup:
    game = MINES_GAMES.get(game_id)
    if not game:
        return InlineKeyboardMarkup(inline_keyboard=[])

    rows = []
    field = game["field"]
    for row in range(5):
        rows.append(
            [
                InlineKeyboardButton(
                    text=field[row * 5 + col],
                    callback_data=f"mines:cell:{game_id}:{row * 5 + col}",
                )
                for col in range(5)
            ]
        )

    opened = len(game.get("opened", []))
    multipliers = get_mines_multipliers(int(game.get("mines_count", 1) or 1))
    payout = round(int(game.get("bet", 0) or 0) * multipliers[opened])
    if opened > 0:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"💸 Забрать {format_balance(payout)} rBits",
                    callback_data=f"mines:collect:{game_id}",
                )
            ]
        )
    else:
        rows.append(
            [
                InlineKeyboardButton(
                    text="❌ Отмена",
                    callback_data=f"mines:cancel:{game_id}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_final_mines_keyboard(field: list[str]) -> InlineKeyboardMarkup:
    rows = []
    for row in range(5):
        rows.append(
            [
                InlineKeyboardButton(
                    text=field[row * 5 + col],
                    callback_data="mines_noop",
                )
                for col in range(5)
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def activate_referral(user_id: int, data: dict, payload: str | None):
    if not payload or not payload.startswith("ref_"):
        return data
    if data.get("ref_activated") or data.get("referred_by"):
        return data

    referral_id = payload[4:].strip()
    if not referral_id.isdigit():
        return data
    if referral_id == str(user_id):
        return data

    ref_data = await load_existing_data(referral_id)
    if not ref_data:
        return data

    ref_data["rbits"] = ref_data.get("rbits", 0) + REFERRAL_REWARD
    ref_data["referrals"] = int(ref_data.get("referrals", 0) or 0) + 1
    await save_data(referral_id, ref_data)

    data["ref_activated"] = True
    data["referred_by"] = referral_id
    await save_data(user_id, data)

    try:
        await bot.send_message(
            referral_id,
            f"{E.tada} <b>По твоей ссылке пришел новый игрок.</b>\n\n"
            f"<blockquote>{E.money} Начислено: {REFERRAL_REWARD} rBits</blockquote>",
        )
    except Exception:
        pass

    return data


async def show_check_claim_view(message: Message, code: str):
    check = load_check(code)
    if not check:
        return await message.answer(f"{E.bang} <b>Такого чека уже нет.</b>")

    user_id = str(message.from_user.id)
    if user_id in check.get("claimed", []):
        return await message.answer(
            f"{E.huh} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, этот чек уже был активирован тобой.</b>"
        )
    if int(check.get("remaining", 0) or 0) <= 0:
        return await message.answer(f"{E.no} <b>Этот чек уже полностью разобрали.</b>")

    await message.answer(
        f"{E.gift} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, тебе доступен чек.</b>\n{gline()}\n"
        f"{E.money} <b>На одного:</b> {format_balance(check['per_user'])} rBits\n"
        f"{E.people} <b>Осталось активаций:</b> {check['remaining']}\n\n"
        f"<blockquote>{E.notification} Нажми кнопку ниже, и средства сразу поступят на баланс.</blockquote>",
        reply_markup=build_check_claim_markup(code, message.from_user.id),
    )


@app_context.dp.message(F.text.lower().in_(["отмена", "/cancel"]))
async def handle_cancel(message: Message, state: FSMContext):
    uid = int(message.from_user.id)
    cancelled = False

    if CAPTCHA_PENDING.pop(uid, None) is not None:
        cancelled = True
    if ADMIN_PENDING_ACTIONS.pop(uid, None) is not None:
        cancelled = True
    if EXCHANGE_PENDING_ACTIONS.pop(uid, None) is not None:
        cancelled = True
    if ADMIN_SETUP_SESSIONS.pop(uid, None) is not None:
        cancelled = True

    current_state = await state.get_state()
    if current_state is not None:
        cancelled = True
    await state.clear()

    if cancelled:
        return await message.answer(f"{E.cancel} <b>Отмена</b>")
    return await message.answer(f"{E.info} <b>Сейчас нечего отменять.</b>")


@app_context.dp.message(Command("capttcha"))
async def captcha_toggle_command(message: Message):
    if message.from_user.id not in SPECIAL_ADMINS:
        return

    settings = await get_captcha_settings()
    if captcha_is_active(settings):
        settings["enabled"] = False
        settings["auto_enabled"] = False
        settings["recent_new_users"] = []
        await save_captcha_settings(settings)
        return await message.answer(f"{E.no} <b>Капча выключена.</b>")

    settings["enabled"] = True
    settings["auto_enabled"] = False
    await save_captcha_settings(settings)
    return await message.answer(f"{E.check_mark} <b>Капча включена.</b>")


@app_context.dp.message(lambda m: int(m.from_user.id) in CAPTCHA_PENDING)
async def handle_captcha_answer(message: Message):
    pending = CAPTCHA_PENDING.get(int(message.from_user.id))
    if not pending:
        return

    answer = re.sub(r"[^A-Za-z0-9]", "", str(message.text or "").upper())
    expected = str(pending.get("answer") or "").upper()
    if answer != expected:
        code = "".join(
            random.choices(
                string.ascii_uppercase + string.digits, k=CAPTCHA_CODE_LENGTH
            )
        )
        pending["answer"] = code
        CAPTCHA_PENDING[int(message.from_user.id)] = pending
        return await message.answer_photo(
            build_captcha_image(code),
            caption=f"{E.no} <b>Неверная капча.</b>\n{gline()}\n"
            f"{E.info} Введи символы с картинки одним сообщением.",
        )

    CAPTCHA_PENDING.pop(int(message.from_user.id), None)
    await message.answer(f"{E.check_mark} <b>Капча пройдена.</b>")
    return await finish_new_user_start(message, str(pending.get("payload") or ""))


@app_context.dp.message(Command("start"))
async def handle_start(message: Message, command: CommandObject):
    id = message.from_user.id
    if command.args == "buy_unban":
        if not get_ban_row(id):
            return await message.answer(f"{E.info} <b>Ты не забанен.</b>")
        try:
            return await send_unban_invoice(message)
        except Exception:
            return await message.answer(
                f"{E.stop} <b>Не удалось создать счёт на разбан.</b>"
            )
    data = await load_existing_data(id)
    if data is None:
        settings = await track_new_user_and_update_captcha(id)
        if captcha_is_active(settings):
            code = "".join(
                random.choices(
                    string.ascii_uppercase + string.digits, k=CAPTCHA_CODE_LENGTH
                )
            )
            CAPTCHA_PENDING[int(id)] = {
                "answer": code,
                "payload": str(command.args or ""),
                "created_at": int(time.time()),
            }
            return await message.answer_photo(
                build_captcha_image(code),
                caption=f"{E.info} <b>Подтверди, что ты не бот.</b>\n{gline()}\n"
                f"{E.notification} Введи символы с картинки одним сообщением.",
            )
        return await finish_new_user_start(message, command.args)

    if command.args and command.args.startswith("check_"):
        return await show_check_claim_view(message, command.args[6:])
    if command.args == "donate":
        return await show_donate_menu(message)
    if command.args == "exchange":
        data = await ensure_user_data_exists(str(message.from_user.id))
        return await message.answer(
            build_exchange_menu_text(data),
            reply_markup=build_exchange_menu_markup(),
        )

    await send_start_welcome(message)


def build_help_menu_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.gamepad} Игры", callback_data="help_open_games"
                ),
                InlineKeyboardButton(
                    text=f"{E.calendar} История", callback_data="help_open_history"
                ),
            ]
        ]
    )


def build_games_menu_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.bar_chart} История игр", callback_data="help_open_history"
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.info} Помощь", callback_data="help_open_help"
                )
            ],
        ]
    )


@app_context.dp.message(Command("help", "questios", "howto", "info"))
@app_context.dp.message(
    F.text.lower().in_(
        [
            "помощь",
            "/help",
            "/help@griskbot",
            "/questios",
            "/questios@griskbot",
            "/howto",
            "/howto@griskbot",
            "/info",
            "/info@griskbot",
        ]
    )
)
async def handle_help_menu(message: Message):
    text = (
        f"{E.info} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, раздел помощи.</b>\n{gline()}\n"
        f"{E.gamepad} <b>Игры:</b> команда <code>игры</code> или <code>/games</code>\n"
        f"{E.money} <b>Баланс:</b> <code>/balance</code>\n"
        f"{E.pin} <b>Профиль:</b> <code>/profile</code>\n"
        f"{E.gift} <b>Бонусы:</b> <code>/bonus</code>, <code>/daily</code>\n"
        f"{E.people} <b>Рефералы:</b> <code>/referrals</code>\n"
        f"{E.bill} <b>Чеки:</b> <code>/check</code>\n"
        f"{E.exchange} <b>Обмен:</b> <code>/exchange</code>\n"
        f"{E.calendar} <b>История игр:</b> <code>/history</code>\n\n"
        f"<blockquote>Для запуска игр просто отправляй название и ставку. Пример: <code>башня 10к</code>, <code>очко все</code>.</blockquote>"
    )
    await message.answer(text, reply_markup=build_help_menu_markup())


@app_context.dp.message(Command("game", "games", "play"))
@app_context.dp.message(
    F.text.lower().in_(
        [
            "игры",
            "/game",
            "/game@griskbot",
            "/games",
            "/games@griskbot",
            "/play",
            "/play@griskbot",
        ]
    )
)
async def handle_games_menu(message: Message):
    text = (
        f"{E.gamepad} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, список игр.</b>\n{gline()}\n"
        f"• {E.tower} <b>Башня</b> — <code>башня 10к</code>\n"
        f"• {E.money} <b>Золото</b> — <code>золото 10к</code>\n"
        f"• {E.dice} <b>Кубик</b> — <code>кубик 10к 5</code>\n"
        f"• {E.diamonds} <b>Алмазы</b> — <code>алмазы 10к 1</code>\n"
        f"• {E.bomb} <b>Мины</b> — <code>мины 10к 3</code>\n"
        f"• {E.lightning} <b>Краш</b> — <code>краш 10к 2</code>\n"
        f"• {E.dice} <b>Риск</b> — <code>риск</code>\n"
        f"• {E.darts} <b>Футбол</b> — <code>футбол 10к гол</code>\n"
        f"• {E.card} <b>Очко</b> — <code>очко 10к</code>\n"
        f"• {E.dice} <b>Баскет</b> — <code>баскет 10к гол</code>\n"
        f"• {E.darts} <b>Дартс</b> — <code>дартс 10к красное</code>\n\n"
        f"<blockquote>{E.info} В большинстве игр можно писать <code>все</code> вместо суммы.</blockquote>"
    )
    await message.answer(text, reply_markup=build_games_menu_markup())


@app_context.dp.callback_query(F.data == "help_open_games")
async def help_open_games(callback: CallbackQuery):
    await callback.message.edit_text(
        f"{E.gamepad} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, список игр.</b>\n{gline()}\n"
        f"• {E.tower} <b>Башня</b> — <code>башня 10к</code>\n"
        f"• {E.money} <b>Золото</b> — <code>золото 10к</code>\n"
        f"• {E.dice} <b>Кубик</b> — <code>кубик 10к 5</code>\n"
        f"• {E.diamonds} <b>Алмазы</b> — <code>алмазы 10к 1</code>\n"
        f"• {E.bomb} <b>Мины</b> — <code>мины 10к 3</code>\n"
        f"• {E.lightning} <b>Краш</b> — <code>краш 10к 2</code>\n"
        f"• {E.dice} <b>Риск</b> — <code>риск</code>\n"
        f"• {E.darts} <b>Футбол</b> — <code>футбол 10к гол</code>\n"
        f"• {E.card} <b>Очко</b> — <code>очко 10к</code>\n"
        f"• {E.dice} <b>Баскет</b> — <code>баскет 10к гол</code>\n"
        f"• {E.darts} <b>Дартс</b> — <code>дартс 10к красное</code>\n\n"
        f"<blockquote>{E.info} В большинстве игр можно писать <code>все</code> вместо суммы.</blockquote>",
        reply_markup=build_games_menu_markup(),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data == "help_open_history")
async def help_open_history(callback: CallbackQuery):
    uid = str(callback.from_user.id)
    _, _, text, kb = await build_recent_games_payload(uid)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@app_context.dp.callback_query(F.data == "help_open_help")
async def help_open_help(callback: CallbackQuery):
    text = (
        f"{E.info} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, раздел помощи.</b>\n{gline()}\n"
        f"{E.gamepad} <b>Игры:</b> команда <code>игры</code> или <code>/games</code>\n"
        f"{E.money} <b>Баланс:</b> <code>/balance</code>\n"
        f"{E.pin} <b>Профиль:</b> <code>/profile</code>\n"
        f"{E.gift} <b>Бонусы:</b> <code>/bonus</code>, <code>/daily</code>\n"
        f"{E.people} <b>Рефералы:</b> <code>/referrals</code>\n"
        f"{E.bill} <b>Чеки:</b> <code>/check</code>\n"
        f"{E.exchange} <b>Обмен:</b> <code>/exchange</code>\n"
        f"{E.calendar} <b>История игр:</b> <code>/history</code>\n\n"
        f"<blockquote>Для запуска игр просто отправляй название и ставку. Пример: <code>башня 10к</code>, <code>очко все</code>.</blockquote>"
    )
    await callback.message.edit_text(text, reply_markup=build_help_menu_markup())
    await callback.answer()


@app_context.dp.message(
    F.text.lower().in_(
        [
            "б",
            "баланс",
            "/balance",
            "/balance@griskbot",
        ]
    )
)
async def handle_balance(message: Message):
    id = message.from_user.id
    data = await load_data(id)
    if not data:
        await create_user_data(id)
        data = await load_data(id)
    await message.reply(
        f"{E.money} <b>{await gsname(message.from_user.first_name, id)}, твой баланс:</b> {format_balance(data['rbits'])} rBits\n{gline()}\n<blockquote>{E.casino} <b>Выиграно:</b> {format_balance(data['won_coins'])} rBits\n{E.pensive} <b>Проиграно:</b> {format_balance(data['lost_coins'])} rBits</blockquote>"
    )


@app_context.dp.message(
    F.text.lower().in_(
        [
            "профиль",
            "профиль",
            "/profile",
            "/profile@griskbot",
        ]
    )
)
async def handle_profile(message: Message):
    id = message.from_user.id
    data = await load_data(id)
    if not data:
        await create_user_data(id)
        data = await load_data(id)
    await message.reply(
        f"{E.pin} <b>Профиль <code>{id}</code></b>\n{gline()}\n"
        f"{E.person} {await gsname(message.from_user.first_name, id)}\n"
        f"{E.lightning} <b>Статус:</b> {STATUSES[data['status']]}\n"
        f"{E.dice} <b>Сыграно игр:</b> {data['played_games']}\n"
        f"{E.casino} <b>Выиграно:</b> {format_balance(data['won_coins'])} rBits\n"
        f"{E.pensive} <b>Проиграно:</b> {format_balance(data['lost_coins'])} rBits\n"
        f"<blockquote>{E.calendar} Дата регистрации: {data['registred_date']}</blockquote>\n{gline()}\n"
        f"{E.money} <b>Баланс:</b> {format_balance(data['rbits'])} rBits\n"
        f"{E.diamond} <b>xPots:</b> {data['xpots']}\n"
    )


@app_context.dp.message(
    F.text.lower().in_(
        [
            "бонус",
            "/bonus",
            "bonus",
            "/bonus@griskbot",
        ]
    )
)
async def hourly_bonus(message: Message):
    try:
        user_id = str(message.from_user.id)
        data = await load_data(user_id)
        if not data:
            await create_user_data(user_id)
            data = await load_data(str(message.from_user.id))

        now = datetime.now(timezone.utc)
        last_bonus = data.get("last_hourly_bonus")
        cooldown = timedelta(hours=1)
        bonus_min = 100
        bonus_max = 500
        come_in = f"{int(cooldown.total_seconds() // 60)} минут"

        if last_bonus:
            last_time = datetime.fromisoformat(last_bonus)
            if now - last_time < cooldown:
                remaining = cooldown - (now - last_time)
                minutes = math.ceil(remaining.total_seconds() / 60)
                return await message.answer(
                    f"{E.huh} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ты уже получил свой бонус!</b>\n\n<blockquote><i>{E.moneeeey} Приходи еще через {minutes} минут!</i></blockquote>"
                )

        try:
            member = await bot.get_chat_member(
                chat_id="@griskchat", user_id=message.from_user.id
            )
            if member.status in ["left", "kicked"]:
                kb = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="💬 Вступить в чат",
                                url="https://t.me/griskchat",
                            )
                        ]
                    ]
                )
                return await message.answer(
                    f'{E.strawberry} {await gsname(message.from_user.first_name, message.from_user.id)}, чтобы получить бонус, вступи в <a href="https://t.me/griskchat">наш чат</a>!',
                    reply_markup=kb,
                    disable_web_page_preview=True,
                )
        except Exception as e:
            return await message.answer(f"Ошибка при проверке подписки.\n{e}")

        bonus = random.randint(bonus_min, bonus_max)
        data["rbits"] = data.get("rbits", 0) + bonus
        data["last_hourly_bonus"] = now.isoformat()
        await save_data(user_id, data)

        await message.answer(
            f"{E.gift} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ты получил {bonus} rBits!</b>\n{gline()}\n"
            f"<blockquote>{E.diamond} <b>Бонус:</b> от {bonus_min} до {bonus_max} rBits\n"
            f"{E.waiting} Приходи еще через {come_in}</blockquote>"
        )
    except Exception as e:
        await handle_error(message.from_user.username, e, message.from_user.id, 104)


@app_context.dp.message(
    F.text.lower().in_(
        [
            "/lottery",
            "лотерея",
            "/lottery@griskbot",
        ]
    )
)
async def lottery_start(message: Message):
    try:
        user_id = str(message.from_user.id)
        data = await load_data(user_id)
        if not data:
            await create_user_data(user_id)
            data = await load_data(user_id)

        now = datetime.now(timezone.utc)
        wait_text = get_lottery_wait_text(now, data.get("last_lottery"))
        if wait_text:
            return await message.answer(
                f"{E.waiting} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ты уже использовал попытку.</b>\n\n"
                f"<blockquote>{E.notification} Новая игра откроется через {wait_text}.</blockquote>"
            )

        sent = await message.answer(
            f"{E.dice} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, выбери один из трёх боксов.</b>\n\n"
            f"<blockquote>{E.gift} В одном из них спрятан приз {format_balance(LOTTERY_PRIZE)} rBits.</blockquote>",
            reply_markup=build_lottery_markup(message.from_user.id),
        )

        cache_key = lottery_cache_key(sent.chat.id, sent.message_id)
        LOTTERY_CACHE[cache_key] = {
            "owner": message.from_user.id,
            "winner": random.randint(0, 2),
        }

        async def clear_lottery_cache(key: str):
            await asyncio.sleep(300)
            LOTTERY_CACHE.pop(key, None)

        asyncio.create_task(clear_lottery_cache(cache_key))
    except Exception as e:
        await handle_error(message.from_user.username, e, message.from_user.id, 109)


@app_context.dp.callback_query(F.data.startswith("lottery_choose:"))
async def lottery_choose(callback: CallbackQuery):
    try:
        _, chosen_raw, owner_raw = callback.data.split(":")
        if str(callback.from_user.id) != owner_raw:
            return await callback.answer(
                "Эта кнопка привязана к другому игроку.",
                show_alert=True,
            )

        cache_key = lottery_cache_key(
            callback.message.chat.id, callback.message.message_id
        )
        cached = LOTTERY_CACHE.pop(cache_key, None)
        if not cached:
            return await callback.answer(
                "Эта попытка уже недоступна. Запусти лотерею заново.",
                show_alert=True,
            )

        user_id = str(callback.from_user.id)
        data = await load_data(user_id)
        now = datetime.now(timezone.utc)
        wait_text = get_lottery_wait_text(now, data.get("last_lottery"))
        if wait_text:
            return await callback.message.edit_text(
                f"{E.waiting} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, новая попытка будет позже.</b>\n\n"
                f"<blockquote>{E.notification} До следующей лотереи осталось {wait_text}.</blockquote>"
            )

        chosen_idx = int(chosen_raw)
        winner_idx = int(cached.get("winner", -1))
        labels = []
        for index in range(3):
            if index == winner_idx:
                labels.append(f"📦 — {format_balance(LOTTERY_PRIZE)} rBits")
            else:
                labels.append("📦 — пусто")

        data["last_lottery"] = now.isoformat()
        if chosen_idx == winner_idx:
            data["rbits"] = data.get("rbits", 0) + LOTTERY_PRIZE
            await save_data(user_id, data)
            return await callback.message.edit_text(
                f"{E.tada} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ты нашёл приз.</b>\n{gline()}\n"
                f"{labels[0]}\n{labels[1]}\n{labels[2]}\n\n"
                f"<blockquote>{E.money} На баланс зачислено {format_balance(LOTTERY_PRIZE)} rBits.</blockquote>"
            )

        await save_data(user_id, data)
        await callback.message.answer(
            f"{E.huh} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, в этот раз мимо.</b>\n{gline()}\n"
            f"{labels[0]}\n{labels[1]}\n{labels[2]}\n\n"
            f"<blockquote>{E.info} Выигрыш лежал в боксе №{winner_idx + 1}.</blockquote>"
        )
    except Exception as e:
        await handle_error(callback.from_user.username, e, callback.from_user.id, 110)
        try:
            await callback.answer(
                "Не удалось завершить лотерею.",
                show_alert=True,
            )
        except Exception:
            pass


@app_context.dp.message(F.text.lower().startswith("башня"))
async def start_tower(message: Message):
    args = str(message.text or "").split()
    if len(args) not in (2, 3):
        return await message.answer(
            f"{E.info} <b>Формат запуска:</b> <code>башня ставка</code>\n\n"
            f"<blockquote>Можно указать мины отдельно: <code>башня 1000 2</code>.</blockquote>"
        )

    user_id = str(message.from_user.id)
    lock = get_tower_lock(user_id)
    async with lock:
        await expire_inactive_games_for_user(user_id)
        data = await load_data(user_id)
        active_tower = data.get("tower")
        if isinstance(active_tower, dict) and active_tower.get("state") == "playing":
            return await message.answer(
                build_tower_status_text(
                    await gsname(message.from_user.first_name, message.from_user.id),
                    active_tower,
                ),
                reply_markup=build_tower_keyboard(message.from_user.id, active_tower),
            )

        balance = int(data.get("rbits", 0) or 0)
        bet_arg = args[1].strip().lower()
        if bet_arg == "все":
            bet = balance
        else:
            bet = parse_bet_input(bet_arg)

        try:
            mines = int(args[2]) if len(args) == 3 else 1
        except Exception:
            mines = 0

        if mines < 1 or mines > 4:
            return await message.answer(
                f"{E.no} <b>Количество мин должно быть от 1 до 4.</b>"
            )
        if bet <= 0:
            return await message.answer(
                f"{E.no} <b>Ставка должна быть больше нуля.</b>"
            )
        if bet < 10:
            return await message.answer(
                f"{E.info} <b>Минимальная ставка для башни — 10 rBits.</b>"
            )
        if bet > balance:
            return await message.answer(
                f"{E.stop} <b>На балансе недостаточно rBits для этой ставки.</b>"
            )

        data["rbits"] = balance - bet
        await save_data(user_id, data)
        try:
            tower = await create_tower_game(user_id, bet, mines)
        except Exception:
            rollback = await load_data(user_id)
            rollback["rbits"] = int(rollback.get("rbits", 0) or 0) + bet
            rollback.pop("tower", None)
            await save_data(user_id, rollback)
            return await message.answer(
                f"{E.stop} <b>Не удалось создать игру.</b>\n\n<blockquote>Ставка возвращена на баланс.</blockquote>"
            )

        await message.answer(
            build_tower_status_text(
                await gsname(message.from_user.first_name, message.from_user.id),
                tower,
            ),
            reply_markup=build_tower_keyboard(message.from_user.id, tower),
        )


@app_context.dp.callback_query(F.data == "tower_noop")
async def tower_noop(callback: CallbackQuery):
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("tower:"))
async def tower_callback(callback: CallbackQuery):
    try:
        _, owner_id, action, *rest = str(callback.data or "").split(":")
    except Exception:
        return await callback.answer()

    if str(callback.from_user.id) != owner_id:
        return await callback.answer(
            "Это не твоя игра.",
            show_alert=True,
        )

    lock = get_tower_lock(owner_id)
    async with lock:
        await expire_inactive_games_for_user(owner_id)
        data = await load_data(owner_id)
        tower = data.get("tower")
        if not isinstance(tower, dict) or tower.get("state") != "playing":
            return await callback.answer(
                "Игра уже завершена или недоступна.",
                show_alert=True,
            )

        bet = int(tower.get("bet", 0) or 0)
        level = int(tower.get("level", 0) or 0)
        mines = int(tower.get("mines", 1) or 1)

        if action == "cancel":
            if level != 0 or tower.get("selected"):
                return await callback.answer(
                    "После первого шага отмена уже недоступна.",
                    show_alert=True,
                )
            data["rbits"] = int(data.get("rbits", 0) or 0) + bet
            push_game_history(data, "tower", bet, "cancelled", 0)
            data.pop("tower", None)
            await save_data(owner_id, data)
            await callback.message.edit_text(
                f"{E.no} <b>Игра отменена.</b>\n\n<blockquote>{E.money} Ставка {format_balance(bet)} rBits возвращена на баланс.</blockquote>"
            )
            return await callback.answer()

        if action == "collect":
            if level <= 0:
                return await callback.answer(
                    "Сначала поднимись хотя бы на один этаж.",
                    show_alert=True,
                )
            payout = round(bet * compute_tower_multiplier(level, mines))
            tower["state"] = "collected"
            data["rbits"] = int(data.get("rbits", 0) or 0) + payout
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + payout
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "tower", bet, "collected", payout)
            data.pop("tower", None)
            await save_data(owner_id, data)
            await callback.message.edit_text(
                f"{E.moneeeey} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ты забрал выигрыш.</b>\n{gline()}\n"
                f"{E.up_trend} <b>Пройдено этажей:</b> {level}/{TOWER_ROWS}\n"
                f"{E.money} <b>Начислено:</b> {format_balance(payout)} rBits",
                reply_markup=build_tower_keyboard(callback.from_user.id, tower),
            )
            return await callback.answer()

        if action != "choose" or not rest:
            return await callback.answer()

        try:
            choice = int(rest[0])
        except Exception:
            return await callback.answer(
                "Не удалось прочитать ход.",
                show_alert=True,
            )

        if choice < 0 or choice > 4:
            return await callback.answer(
                "Неверная клетка.",
                show_alert=True,
            )
        if len(tower.get("selected", [])) > level:
            return await callback.answer(
                "Этот этаж уже выбран.",
                show_alert=True,
            )

        bombs = tower.get("bombs", [])
        tower.setdefault("selected", []).append(choice)
        if level >= len(bombs) or bombs[level][choice] == 1:
            tower["lost"] = True
            tower["state"] = "lost"
            data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "tower", bet, "lost", 0)
            data.pop("tower", None)
            await save_data(owner_id, data)
            await callback.message.edit_text(
                f"{E.boom} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, башня рухнула.</b>\n{gline()}\n"
                f"{E.bill} <b>Ставка сгорела:</b> {format_balance(bet)} rBits\n"
                f"{E.up_trend} <b>Пройдено этажей:</b> {level}/{TOWER_ROWS}",
                reply_markup=build_tower_keyboard(callback.from_user.id, tower),
            )
            return await callback.answer()

        tower["level"] = level + 1
        if tower["level"] >= TOWER_ROWS:
            payout = round(bet * compute_tower_multiplier(TOWER_ROWS, mines))
            tower["state"] = "won"
            data["rbits"] = int(data.get("rbits", 0) or 0) + payout
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + payout
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "tower", bet, "won", payout)
            data.pop("tower", None)
            await save_data(owner_id, data)
            await callback.message.edit_text(
                f"{E.tada} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, вершина взята.</b>\n{gline()}\n"
                f"{E.fire} <b>Множитель:</b> x{compute_tower_multiplier(TOWER_ROWS, mines)}\n"
                f"{E.money} <b>Выигрыш:</b> {format_balance(payout)} rBits",
                reply_markup=build_tower_keyboard(callback.from_user.id, tower),
            )
            return await callback.answer()

        touch_game(tower)
        data["tower"] = tower
        await save_data(owner_id, data)
        await callback.message.edit_text(
            build_tower_status_text(
                await gsname(callback.from_user.first_name, callback.from_user.id),
                tower,
            ),
            reply_markup=build_tower_keyboard(callback.from_user.id, tower),
        )
        await callback.answer()


@app_context.dp.message(F.text.lower().startswith("золото"))
async def start_gold_game(message: Message):
    parts = str(message.text or "").split()
    if len(parts) != 2:
        return await message.answer(
            f"{E.info} <b>Формат запуска:</b> <code>золото ставка</code>\n\n"
            f"<blockquote>Например: <code>золото 2500</code> или <code>золото все</code>.</blockquote>"
        )

    user_id = str(message.from_user.id)
    lock = get_gold_lock(user_id)
    async with lock:
        await expire_inactive_games_for_user(user_id)
        data = await load_data(user_id)
        active_game = data.get("gold_game")
        if isinstance(active_game, dict) and active_game.get("state") == "playing":
            return await message.answer(
                await render_gold_game_text(message.from_user.id, active_game),
                reply_markup=build_gold_keyboard(
                    message.from_user.id,
                    int(active_game.get("current_level", 0) or 0),
                ),
            )

        balance = int(data.get("rbits", 0) or 0)
        arg = parts[1].strip().lower()
        bet = balance if arg == "все" else parse_bet_input(arg)
        if bet <= 0:
            return await message.answer(f"{E.no} <b>Ставка указана неверно.</b>")
        if bet < 10:
            return await message.answer(
                f"{E.info} <b>Минимальная ставка для золота — 10 rBits.</b>"
            )
        if bet > balance:
            return await message.answer(
                f"{E.stop} <b>На балансе не хватает rBits для этой ставки.</b>"
            )

        game = {
            "stake": int(bet),
            "bad_cells": [random.randint(0, 1) for _ in GOLD_MULTIPLIERS],
            "current_level": 0,
            "path": [],
            "state": "playing",
        }
        touch_game(game)
        data["rbits"] = balance - bet
        data["gold_game"] = game
        await save_data(user_id, data)

        await message.answer(
            await render_gold_game_text(message.from_user.id, game),
            reply_markup=build_gold_keyboard(message.from_user.id, 0),
        )


@app_context.dp.callback_query(F.data.startswith("gold:"))
async def gold_callback(callback: CallbackQuery):
    parts = str(callback.data or "").split(":")
    if len(parts) != 3 and len(parts) != 4:
        return await callback.answer()

    _, owner_id, action, *rest = parts
    if str(callback.from_user.id) != owner_id:
        return await callback.answer(
            "Это не твоя игра.",
            show_alert=True,
        )

    lock = get_gold_lock(owner_id)
    async with lock:
        await expire_inactive_games_for_user(owner_id)
        data = await load_data(owner_id)
        game = data.get("gold_game")
        if not isinstance(game, dict) or game.get("state") != "playing":
            return await callback.answer(
                "Игра уже завершена.",
                show_alert=True,
            )

        stake = int(game.get("stake", 0) or 0)
        level = int(game.get("current_level", 0) or 0)

        if action == "cancel":
            if level != 0:
                return await callback.answer(
                    "После первого выбора отмена недоступна.",
                    show_alert=True,
                )
            data["rbits"] = int(data.get("rbits", 0) or 0) + stake
            push_game_history(data, "gold", stake, "cancelled", 0)
            data.pop("gold_game", None)
            await save_data(owner_id, data)
            await callback.message.edit_text(
                f"{E.no} <b>Игра отменена.</b>\n\n<blockquote>{E.money} Ставка {format_balance(stake)} rBits возвращена на баланс.</blockquote>"
            )
            return await callback.answer()

        if action == "collect":
            if level <= 0:
                return await callback.answer(
                    "Сначала нужно пройти хотя бы один уровень.",
                    show_alert=True,
                )
            multiplier = GOLD_MULTIPLIERS[level - 1]
            winnings = int(round(stake * multiplier))
            game["state"] = "collected"
            data["rbits"] = int(data.get("rbits", 0) or 0) + winnings
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + winnings
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "gold", stake, "collected", winnings)
            data.pop("gold_game", None)
            await save_data(owner_id, data)
            await callback.message.edit_text(
                await render_gold_result_text(
                    callback.from_user.id, game, "collected", winnings
                )
            )
            return await callback.answer()

        if action != "choose" or not rest:
            return await callback.answer()

        try:
            choice = int(rest[0])
        except Exception:
            return await callback.answer(
                "Не удалось разобрать выбор.",
                show_alert=True,
            )

        if choice not in (0, 1):
            return await callback.answer(
                "Неверная ячейка.",
                show_alert=True,
            )
        if level < 0 or level >= len(GOLD_MULTIPLIERS):
            return await callback.answer(
                "Уровень игры повреждён.",
                show_alert=True,
            )

        game["path"].append(choice)
        if int(game["bad_cells"][level]) == choice:
            game["state"] = "lost"
            data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + stake
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "gold", stake, "lost", 0)
            data.pop("gold_game", None)
            await save_data(owner_id, data)
            await callback.message.edit_text(
                await render_gold_result_text(callback.from_user.id, game, "lost")
            )
            return await callback.answer()

        game["current_level"] = level + 1
        if game["current_level"] >= len(GOLD_MULTIPLIERS):
            multiplier = GOLD_MULTIPLIERS[-1]
            winnings = int(round(stake * multiplier))
            game["state"] = "won"
            data["rbits"] = int(data.get("rbits", 0) or 0) + winnings
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + winnings
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "gold", stake, "won", winnings)
            data.pop("gold_game", None)
            await save_data(owner_id, data)
            await callback.message.edit_text(
                await render_gold_result_text(
                    callback.from_user.id, game, "won", winnings
                )
            )
            return await callback.answer()

        touch_game(game)
        data["gold_game"] = game
        await save_data(owner_id, data)
        await callback.message.edit_text(
            await render_gold_game_text(callback.from_user.id, game),
            reply_markup=build_gold_keyboard(
                callback.from_user.id, game["current_level"]
            ),
        )
        await callback.answer()


@app_context.dp.message(F.text.lower().startswith("кубик"))
async def handle_cube_game(message: Message):
    parts = str(message.text or "").strip().split()
    bet_types = {
        "1": ("1", 5.8),
        "2": ("2", 5.8),
        "3": ("3", 5.8),
        "4": ("4", 5.8),
        "5": ("5", 5.8),
        "6": ("6", 5.8),
        "чет": ("чет", 1.94),
        "нечет": (
            "нечет",
            1.94,
        ),
        "б": ("больше", 1.94),
        "м": ("меньше", 2.9),
        "больше": (
            "больше",
            1.94,
        ),
        "меньше": (
            "меньше",
            2.9,
        ),
        "р": ("равно", 5.8),
        "равно": ("равно", 5.8),
    }

    if len(parts) != 3:
        return await message.answer(
            f"{E.info} <b>Формат игры:</b> <code>кубик ставка выбор</code>\n\n"
            f"<blockquote>Примеры: <code>кубик 500 5</code>, <code>кубик все нечет</code>, <code>кубик 1к равно</code>.</blockquote>"
        )

    user_id = str(message.from_user.id)
    await expire_inactive_games_for_user(user_id)
    data = await load_data(user_id)
    if not data:
        await create_user_data(user_id)
        data = await load_data(user_id)

    bet_arg = parts[1].strip().lower()
    choice_arg = parts[2].strip().lower()
    if choice_arg not in bet_types:
        return await message.answer(
            f"{E.no} <b>Не удалось понять выбор.</b>\n\n<blockquote>Доступно: 1-6, чет, нечет, больше, меньше, равно.</blockquote>"
        )

    bet = (
        int(data.get("rbits", 0) or 0) if bet_arg == "все" else parse_bet_input(bet_arg)
    )
    balance = int(data.get("rbits", 0) or 0)
    if bet <= 0:
        return await message.answer(f"{E.no} <b>Ставка указана неверно.</b>")
    if bet < 10:
        return await message.answer(
            f"{E.info} <b>Минимальная ставка для кубика — 10 rBits.</b>"
        )
    if bet > balance:
        return await message.answer(
            f"{E.stop} <b>На балансе не хватает rBits для этой ставки.</b>"
        )

    data["rbits"] = balance - bet
    await save_data(user_id, data)

    dice_message = await message.answer_dice(emoji="🎲")
    await asyncio.sleep(3)

    number = int(dice_message.dice.value)
    display_choice, multiplier = bet_types[choice_arg]
    is_win = False
    if choice_arg.isdigit():
        is_win = number == int(choice_arg)
    elif choice_arg == "чет":
        is_win = number % 2 == 0
    elif choice_arg == "нечет":
        is_win = number % 2 == 1
    elif choice_arg in {"б", "больше"}:
        is_win = number in {4, 5, 6}
    elif choice_arg in {"м", "меньше"}:
        is_win = number in {1, 2}
    elif choice_arg in {"р", "равно"}:
        is_win = number == 3

    data = await load_data(user_id)
    if is_win:
        winnings = int(round(bet * multiplier))
        data["rbits"] = int(data.get("rbits", 0) or 0) + winnings
        data["won_coins"] = int(data.get("won_coins", 0) or 0) + winnings
        data["played_games"] = int(data.get("played_games", 0) or 0) + 1
        push_game_history(data, "cube", bet, "won", winnings)
        await save_data(user_id, data)
        return await message.answer(
            f"{E.tada} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ставка сыграла.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Поставлено:</b> {format_balance(bet)} rBits\n"
            f"{E.dice} <b>Выбор:</b> {escape(display_choice)}\n"
            f"{E.money} <b>Начислено:</b> {format_balance(winnings)} rBits / x{multiplier}\n"
            f"<blockquote>{E.lightning} Выпало число {number}.</blockquote>"
        )

    data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
    data["played_games"] = int(data.get("played_games", 0) or 0) + 1
    push_game_history(data, "cube", bet, "lost", 0)
    await save_data(user_id, data)
    await message.answer(
        f"{E.sad} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, в этот раз без выигрыша.</b>\n{gline()}\n"
        f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
        f"{E.dice} <b>Выбор:</b> {escape(display_choice)}\n"
        f"<blockquote>{E.lightning} Выпало число {number}.</blockquote>"
    )


@app_context.dp.message(F.text.lower().startswith("алмазы"))
async def start_diamonds(message: Message):
    parts = str(message.text or "").strip().split()
    if len(parts) not in (2, 3):
        return await message.answer(
            f"{E.info} <b>Формат игры:</b> <code>алмазы ставка [мины]</code>\n\n"
            f"<blockquote>Примеры: <code>алмазы 5000 1</code>, <code>алмазы все 2</code>.</blockquote>"
        )

    user_id = str(message.from_user.id)
    lock = get_diamond_lock(user_id)
    async with lock:
        await expire_inactive_games_for_user(user_id)
        balance_data = await load_data(user_id)
        bet_arg = parts[1].strip().lower()
        bet = (
            int(balance_data.get("rbits", 0) or 0)
            if bet_arg == "все"
            else parse_bet_input(bet_arg)
        )
        try:
            mines_amount = int(parts[2]) if len(parts) == 3 else 1
        except Exception:
            mines_amount = 0

        if mines_amount not in (1, 2):
            return await message.answer(
                f"{E.no} <b>Для алмазов доступно только 1 или 2 мины.</b>"
            )
        if bet <= 0:
            return await message.answer(f"{E.no} <b>Ставка указана неверно.</b>")
        if bet < 10:
            return await message.answer(
                f"{E.info} <b>Минимальная ставка для алмазов — 10 rBits.</b>"
            )
        if bet > int(balance_data.get("rbits", 0) or 0):
            return await message.answer(
                f"{E.stop} <b>На балансе не хватает rBits для этой ставки.</b>"
            )

        balance_data["rbits"] = int(balance_data.get("rbits", 0) or 0) - bet
        await save_data(user_id, balance_data)
        game_id = await start_diamonds_game(user_id, bet, mines_amount)
        await message.answer(
            f"{E.diamond} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, игра началась.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
            f"{E.bomb} <b>Мин в ряду:</b> {mines_amount}\n"
            f"{E.up_trend} <b>Ряд:</b> 1/{DIAMOND_ROWS}\n"
            f"{E.money} <b>Следующий множитель:</b> x{round(calc_diamond_next_multiplier(get_diamond_state(game_id)), 2)}",
            reply_markup=build_diamonds_keyboard(game_id),
        )


@app_context.dp.callback_query(F.data == "diam_noop")
async def diam_noop(callback: CallbackQuery):
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("diam_choose:"))
async def on_diam_choose(callback: CallbackQuery):
    try:
        _, game_id, idx_raw = str(callback.data or "").split(":")
        choice = int(idx_raw)
    except Exception:
        return await callback.answer(
            "Некорректный ход.",
            show_alert=True,
        )

    state = get_diamond_state(game_id)
    if not state:
        return await callback.answer(
            "Игра уже недоступна.",
            show_alert=True,
        )
    if str(callback.from_user.id) != str(state.get("uid")):
        return await callback.answer(
            "Это не твоя игра.",
            show_alert=True,
        )

    lock = get_diamond_lock(str(state.get("uid")))
    async with lock:
        state = get_diamond_state(game_id)
        await expire_inactive_games_for_user(str(callback.from_user.id))
        state = get_diamond_state(game_id)
        if not state or state.get("state") != "playing":
            return await callback.answer(
                "Игра уже завершена.",
                show_alert=True,
            )

        level = int(state.get("level", 0) or 0)
        if choice < 0 or choice >= DIAMOND_COLUMNS:
            return await callback.answer(
                "Неверная клетка.",
                show_alert=True,
            )

        next_multiplier = calc_diamond_next_multiplier(state) or 1.0
        if len(state.get("selected", [])) <= level:
            state.setdefault("selected", []).append(choice)

        if state["bombs"][level][choice] == 1:
            state["lost"] = True
            state["state"] = "lost"
            data = await load_data(str(state["uid"]))
            bet = int(state.get("bet", 0) or 0)
            data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "diamond", bet, "lost", 0)
            await save_data(str(state["uid"]), data)
            await callback.message.edit_text(
                f"{E.boom} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ты открыл мину.</b>\n{gline()}\n"
                f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
                f"{E.up_trend} <b>Пройдено рядов:</b> {level}/{DIAMOND_ROWS}",
                reply_markup=build_final_diamonds_keyboard(game_id),
            )
            cleanup_diamond_game(game_id)
            return await callback.answer()

        state.setdefault("multipliers_history", []).append(next_multiplier)
        state["level"] = level + 1
        total_multiplier = diamond_total_multiplier(state)
        current_prize = int(round(int(state.get("bet", 0) or 0) * total_multiplier))

        if state["level"] >= DIAMOND_ROWS:
            state["state"] = "won"
            data = await load_data(str(state["uid"]))
            data["rbits"] = int(data.get("rbits", 0) or 0) + current_prize
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + current_prize
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(
                data, "diamond", state.get("bet", 0), "won", current_prize
            )
            await save_data(str(state["uid"]), data)
            await callback.message.edit_text(
                f"{E.trophy} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ты прошёл все ряды.</b>\n{gline()}\n"
                f"{E.money} <b>Выигрыш:</b> {format_balance(current_prize)} rBits\n"
                f"{E.fire} <b>Итоговый множитель:</b> x{round(total_multiplier, 2)}",
                reply_markup=build_final_diamonds_keyboard(game_id),
            )
            cleanup_diamond_game(game_id)
            return await callback.answer()

        touch_game(state)
        DIAMOND_GAMES[game_id] = state
        await callback.message.edit_text(
            f"{E.diamonds} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, продолжаем подъём.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(state['bet'])} rBits\n"
            f"{E.bomb} <b>Мин в ряду:</b> {state['mines_amount']}\n"
            f"{E.money} <b>Текущий выигрыш:</b> {format_balance(current_prize)} rBits\n"
            f"{E.fire} <b>Текущий множитель:</b> x{round(total_multiplier, 2)}\n"
            f"{E.up_trend} <b>Ряд:</b> {state['level'] + 1}/{DIAMOND_ROWS}",
            reply_markup=build_diamonds_keyboard(game_id),
        )
        await callback.answer()


@app_context.dp.callback_query(F.data.startswith("diam_collect:"))
async def on_diam_collect(callback: CallbackQuery):
    try:
        _, game_id = str(callback.data or "").split(":")
    except Exception:
        return await callback.answer()

    state = get_diamond_state(game_id)
    if not state:
        return await callback.answer(
            "Игра уже недоступна.",
            show_alert=True,
        )
    if str(callback.from_user.id) != str(state.get("uid")):
        return await callback.answer(
            "Это не твоя игра.",
            show_alert=True,
        )

    lock = get_diamond_lock(str(state.get("uid")))
    async with lock:
        state = get_diamond_state(game_id)
        await expire_inactive_games_for_user(str(callback.from_user.id))
        state = get_diamond_state(game_id)
        if not state or state.get("state") != "playing":
            return await callback.answer(
                "Игра уже завершена.",
                show_alert=True,
            )
        if int(state.get("level", 0) or 0) <= 0:
            return await callback.answer(
                "Сначала открой хотя бы один безопасный алмаз.",
                show_alert=True,
            )

        payout = int(
            round(int(state.get("bet", 0) or 0) * diamond_total_multiplier(state))
        )
        state["state"] = "collected"
        data = await load_data(str(state["uid"]))
        data["rbits"] = int(data.get("rbits", 0) or 0) + payout
        data["won_coins"] = int(data.get("won_coins", 0) or 0) + payout
        data["played_games"] = int(data.get("played_games", 0) or 0) + 1
        push_game_history(data, "diamond", state.get("bet", 0), "collected", payout)
        await save_data(str(state["uid"]), data)
        await callback.message.edit_text(
            f"{E.moneeeey} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ты забрал алмазы.</b>\n{gline()}\n"
            f"{E.money} <b>Начислено:</b> {format_balance(payout)} rBits\n"
            f"{E.fire} <b>Множитель:</b> x{round(diamond_total_multiplier(state), 2)}",
            reply_markup=build_final_diamonds_keyboard(game_id),
        )
        cleanup_diamond_game(game_id)
        await callback.answer()


@app_context.dp.callback_query(F.data.startswith("diam_cancel:"))
async def on_diam_cancel(callback: CallbackQuery):
    try:
        _, game_id = str(callback.data or "").split(":")
    except Exception:
        return await callback.answer()

    state = get_diamond_state(game_id)
    if not state:
        return await callback.answer(
            "Игра уже недоступна.",
            show_alert=True,
        )
    if str(callback.from_user.id) != str(state.get("uid")):
        return await callback.answer(
            "Это не твоя игра.",
            show_alert=True,
        )

    lock = get_diamond_lock(str(state.get("uid")))
    async with lock:
        state = get_diamond_state(game_id)
        await expire_inactive_games_for_user(str(callback.from_user.id))
        state = get_diamond_state(game_id)
        if not state or state.get("state") != "playing":
            return await callback.answer(
                "Игра уже завершена.",
                show_alert=True,
            )
        if int(state.get("level", 0) or 0) != 0:
            return await callback.answer(
                "После первого ряда отмена уже недоступна.",
                show_alert=True,
            )

        data = await load_data(str(state["uid"]))
        bet = int(state.get("bet", 0) or 0)
        data["rbits"] = int(data.get("rbits", 0) or 0) + bet
        push_game_history(data, "diamond", bet, "cancelled", 0)
        await save_data(str(state["uid"]), data)
        cleanup_diamond_game(game_id)
        await callback.message.edit_text(
            f"{E.no} <b>Игра отменена.</b>\n\n<blockquote>{E.money} Ставка {format_balance(bet)} rBits возвращена на баланс.</blockquote>"
        )
        await callback.answer()


@app_context.dp.message(F.text.lower().startswith("мины"))
async def start_mines(message: Message):
    parts = str(message.text or "").strip().split()
    if len(parts) < 2:
        return await message.answer(
            f"{E.info} <b>Формат игры:</b> <code>мины ставка [количество_мин]</code>\n\n"
            f"<blockquote>Примеры: <code>мины 300</code>, <code>мины 300 3</code>, <code>мины все</code>.</blockquote>"
        )

    user_id = str(message.from_user.id)
    lock = get_mines_lock(user_id)
    async with lock:
        await expire_inactive_games_for_user(user_id)
        data = await load_data(user_id)
        balance = int(data.get("rbits", 0) or 0)

        bet_arg = parts[1].strip().lower()
        bet = balance if bet_arg == "все" else parse_bet_input(bet_arg)
        if bet < 10:
            return await message.answer(
                f"{E.info} <b>Минимальная ставка для мин — 10 rBits.</b>"
            )
        if bet > balance:
            return await message.answer(
                f"{E.stop} <b>На балансе не хватает rBits для этой ставки.</b>"
            )

        mines_count = 1
        if len(parts) >= 3:
            try:
                mines_count = int(parts[2])
            except Exception:
                mines_count = 0
        if mines_count < 1 or mines_count > 6:
            return await message.answer(
                f"{E.no} <b>Количество мин должно быть от 1 до 6.</b>"
            )

        data["rbits"] = balance - bet
        await save_data(user_id, data)

        game_id = new_mines_game_id()
        try:
            mines = random.sample(range(25), mines_count)
            MINES_GAMES[game_id] = {
                "game_id": game_id,
                "bet": int(bet),
                "field": [f"{E.question}"] * 25,
                "opened": [],
                "mines": mines,
                "mines_count": mines_count,
                "owner": user_id,
                "state": "playing",
            }
            touch_game(MINES_GAMES[game_id])
            multipliers = get_mines_multipliers(mines_count)
            first_step = multipliers[1] if len(multipliers) > 1 else 1.0
            await message.answer(
                f"{E.bomb} <b>Мины запущены.</b>\n{gline()}\n"
                f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
                f"{E.tnt} <b>Мин на поле:</b> {mines_count}\n"
                f"{E.money} <b>После первого открытия можно забрать:</b> {format_balance(round(bet * first_step))} rBits\n"
                f"{E.fire} <b>Первый множитель:</b> x{round(first_step, 2)}",
                reply_markup=build_mines_keyboard(game_id),
            )
        except Exception:
            MINES_GAMES.pop(game_id, None)
            rollback = await load_data(user_id)
            rollback["rbits"] = int(rollback.get("rbits", 0) or 0) + bet
            await save_data(user_id, rollback)
            return await message.answer(
                f"{E.stop} <b>Не удалось подготовить поле.</b>\n\n<blockquote>Ставка возвращена.</blockquote>"
            )


@app_context.dp.callback_query(F.data == "mines_noop")
async def mines_noop(callback: CallbackQuery):
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("mines:"))
async def handle_mines(callback: CallbackQuery):
    parts = str(callback.data or "").split(":")
    if len(parts) < 3:
        return await callback.answer(
            "Некорректные данные.",
            show_alert=True,
        )

    _, action, game_id, *rest = parts
    game = MINES_GAMES.get(game_id)
    if not game:
        return await callback.answer(
            "Игра уже недоступна.",
            show_alert=True,
        )
    if str(callback.from_user.id) != str(game.get("owner")):
        return await callback.answer(
            "Это не твоя игра.",
            show_alert=True,
        )

    owner_id = str(game["owner"])
    lock = get_mines_lock(owner_id)
    async with lock:
        await expire_inactive_games_for_user(owner_id)
        game = MINES_GAMES.get(game_id)
        if not game or game.get("state") != "playing":
            return await callback.answer(
                "Игра уже завершена.",
                show_alert=True,
            )

        if action == "cancel":
            if game.get("opened"):
                return await callback.answer(
                    "После открытия клеток отмена недоступна.",
                    show_alert=True,
                )
            data = await load_data(owner_id)
            bet = int(game.get("bet", 0) or 0)
            data["rbits"] = int(data.get("rbits", 0) or 0) + bet
            push_game_history(data, "mines", bet, "cancelled", 0)
            await save_data(owner_id, data)
            MINES_GAMES.pop(game_id, None)
            await callback.message.edit_text(
                f"{E.no} <b>Игра отменена.</b>\n\n<blockquote>{E.money} Ставка {format_balance(bet)} rBits возвращена на баланс.</blockquote>"
            )
            return await callback.answer()

        if action == "collect":
            opened = len(game.get("opened", []))
            if opened <= 0:
                return await callback.answer(
                    "Сначала открой хотя бы одну клетку.",
                    show_alert=True,
                )
            multipliers = get_mines_multipliers(int(game.get("mines_count", 1) or 1))
            payout = round(int(game.get("bet", 0) or 0) * multipliers[opened])
            data = await load_data(owner_id)
            data["rbits"] = int(data.get("rbits", 0) or 0) + payout
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + payout
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "mines", game.get("bet", 0), "collected", payout)

            final_field = game["field"][:]
            for idx in game["mines"]:
                final_field[idx] = f"{E.bomb}"
            for idx in game["opened"]:
                final_field[idx] = f"{E.money}"

            await save_data(owner_id, data)
            MINES_GAMES.pop(game_id, None)
            await callback.message.edit_text(
                f"{E.moneeeey} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ты остановился вовремя.</b>\n{gline()}\n"
                f"{E.money} <b>Начислено:</b> {format_balance(payout)} rBits\n"
                f"{E.up_trend} <b>Открыто клеток:</b> {opened}",
                reply_markup=build_final_mines_keyboard(final_field),
            )
            return await callback.answer()

        if action != "cell" or not rest:
            return await callback.answer()

        try:
            idx = int(rest[0])
        except Exception:
            return await callback.answer(
                "Некорректная клетка.",
                show_alert=True,
            )

        if idx < 0 or idx >= 25:
            return await callback.answer(
                "Некорректная клетка.",
                show_alert=True,
            )
        if idx in game["opened"]:
            return await callback.answer(
                "Эта клетка уже открыта.",
                show_alert=True,
            )

        if idx in game["mines"]:
            final_field = game["field"][:]
            for mine_idx in game["mines"]:
                final_field[mine_idx] = f"{E.bomb}"
            for safe_idx in game["opened"]:
                final_field[safe_idx] = f"{E.money}"
            final_field[idx] = f"{E.boom}"

            data = await load_data(owner_id)
            bet = int(game.get("bet", 0) or 0)
            data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "mines", bet, "lost", 0)
            await save_data(owner_id, data)
            MINES_GAMES.pop(game_id, None)
            await callback.message.edit_text(
                f"{E.boom} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ты попал на мину.</b>\n{gline()}\n"
                f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
                f"{E.up_trend} <b>Открыто клеток:</b> {len(game['opened'])}",
                reply_markup=build_final_mines_keyboard(final_field),
            )
            return await callback.answer()

        game["opened"].append(idx)
        game["field"][idx] = f"{E.money}"
        touch_game(game)
        MINES_GAMES[game_id] = game
        opened = len(game["opened"])
        multipliers = get_multipliers_for_mines_count(
            int(game.get("mines_count", 1) or 1)
        )
        next_multiplier = (
            multipliers[opened + 1]
            if opened + 1 < len(multipliers)
            else multipliers[-1]
        )
        current_payout = round(int(game.get("bet", 0) or 0) * multipliers[opened])
        await callback.message.edit_text(
            f"{E.diamond} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, безопасная клетка найдена.</b>\n{gline()}\n"
            f"{E.money} <b>Если забрать сейчас:</b> {format_balance(current_payout)} rBits\n"
            f"{E.fire} <b>Следующий множитель:</b> x{round(next_multiplier, 2)}\n"
            f"{E.up_trend} <b>Открыто клеток:</b> {opened}",
            reply_markup=build_mines_keyboard(game_id),
        )
        await callback.answer()


@app_context.dp.message(F.text.lower().startswith("риск"))
async def handle_risk_game(message: Message):
    user_id = str(message.from_user.id)
    await expire_inactive_games_for_user(user_id)
    data = await load_data(user_id)
    if not data:
        await create_user_data(user_id)
        data = await load_data(user_id)

    balance = int(data.get("rbits", 0) or 0)
    if balance <= 0:
        return await message.answer(
            f"{E.stop} <b>На балансе нет rBits для игры.</b>\n\n"
            f"<blockquote>{E.info} В игре «Риск» ставка всегда равна всему балансу.</blockquote>"
        )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{E.dice} Бросить кубик",
                    callback_data=f"risk_confirm:{user_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.no} Отмена",
                    callback_data=f"risk_cancel:{user_id}",
                )
            ],
        ]
    )
    await message.answer(
        f"{E.dice} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, подтверждение игры «Риск».</b>\n{gline()}\n"
        f"{E.flying_money} <b>Ставка:</b> весь баланс, {format_balance(balance)} rBits\n"
        f"{E.money} <b>Выигрыш:</b> x1.9 / {format_balance(int(balance * 1.9))} rBits\n"
        f"<blockquote>{E.info} Нажми кнопку ниже, чтобы подтвердить бросок. Победа выпадает на 1-2-3, поражение на 4-5-6.</blockquote>",
        reply_markup=kb,
    )


@app_context.dp.callback_query(F.data.startswith("risk_confirm:"))
async def risk_confirm(callback: CallbackQuery):
    try:
        _, owner_id = str(callback.data or "").split(":", 1)
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)

    if str(callback.from_user.id) != owner_id:
        return await callback.answer("Это не твоя игра.", show_alert=True)

    await expire_inactive_games_for_user(owner_id)
    data = await load_data(owner_id)
    balance = int(data.get("rbits", 0) or 0)
    if balance <= 0:
        await callback.message.edit_text(
            f"{E.stop} <b>На балансе нет rBits для игры.</b>\n\n"
            f"<blockquote>{E.info} В игре «Риск» ставка всегда равна всему балансу.</blockquote>"
        )
        return await callback.answer()

    bet = balance
    data["rbits"] = 0
    await save_data(owner_id, data)

    await callback.message.edit_reply_markup(reply_markup=None)
    dice_message = await callback.message.answer_dice(emoji="🎲")
    await asyncio.sleep(3)
    roll = int(dice_message.dice.value)

    data = await load_data(owner_id)
    if roll <= 3:
        winnings = int(bet * 1.9)
        data["rbits"] = int(data.get("rbits", 0) or 0) + winnings
        data["won_coins"] = int(data.get("won_coins", 0) or 0) + winnings
        data["played_games"] = int(data.get("played_games", 0) or 0) + 1
        push_game_history(data, "risk", bet, "won", winnings)
        await save_data(owner_id, data)
        await callback.message.edit_text(
            f"{E.fire} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ты победил.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
            f"{E.dice} <b>Выпало:</b> {roll}\n"
            f"{E.money} <b>Начислено:</b> {format_balance(winnings)} rBits (x1.9)\n"
            f"<blockquote>{E.check_mark} Победа выпадает на 1-2-3.</blockquote>"
        )
        return await callback.answer()

    data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
    data["played_games"] = int(data.get("played_games", 0) or 0) + 1
    push_game_history(data, "risk", bet, "lost", 0)
    await save_data(owner_id, data)
    await callback.message.edit_text(
        f"{E.boom} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ты проиграл.</b>\n{gline()}\n"
        f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
        f"{E.dice} <b>Выпало:</b> {roll}\n"
        f"<blockquote>{E.no} Поражение выпадает на 4-5-6.</blockquote>"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("risk_cancel:"))
async def risk_cancel(callback: CallbackQuery):
    try:
        _, owner_id = str(callback.data or "").split(":", 1)
    except Exception:
        return await callback.answer()

    if str(callback.from_user.id) != owner_id:
        return await callback.answer("Это не твоя игра.", show_alert=True)

    await callback.message.edit_text(
        f"{E.no} <b>Игра отменена.</b>\n\n"
        f"<blockquote>{E.money} Баланс не изменён.</blockquote>"
    )
    await callback.answer()


@app_context.dp.message(F.text.lower().startswith("краш"))
async def handle_crash(message: Message):
    try:
        args = str(message.text or "").strip().split()
        if len(args) != 3:
            return await message.answer(
                f"{E.info} <b>Формат игры:</b> <code>краш ставка множитель</code>\n\n"
                f"<blockquote>Примеры: <code>краш 100 2.5</code>, <code>краш все 5</code>.</blockquote>"
            )

        user_id = str(message.from_user.id)
        data = await load_data(user_id)
        if not data:
            await create_user_data(user_id)
            data = await load_data(user_id)

        balance = int(data.get("rbits", 0) or 0)
        bet = balance if args[1].lower() == "все" else parse_bet_input(args[1])
        try:
            target_multiplier = float(args[2].replace(",", "."))
        except Exception:
            return await message.answer(
                f"{E.no} <b>Не удалось прочитать множитель.</b>\n\n<blockquote>Укажи число от 1.01 до 10.</blockquote>"
            )

        if bet < 10:
            return await message.answer(
                f"{E.info} <b>Минимальная ставка для краша — 10 rBits.</b>"
            )
        if bet > balance:
            return await message.answer(
                f"{E.stop} <b>На балансе не хватает rBits для этой ставки.</b>"
            )
        if target_multiplier < 1.01 or target_multiplier > 10:
            return await message.answer(
                f"{E.no} <b>Точка выхода должна быть в диапазоне от 1.01x до 10x.</b>"
            )

        data["rbits"] = balance - bet

        roll = random.random()
        if roll < 0.06:
            crash_multiplier = 1.00
        elif roll < 0.55:
            crash_multiplier = round(random.uniform(1.01, 1.80), 2)
        elif roll < 0.80:
            crash_multiplier = round(random.uniform(1.81, 2.80), 2)
        elif roll < 0.93:
            crash_multiplier = round(random.uniform(2.81, 4.50), 2)
        elif roll < 0.985:
            crash_multiplier = round(random.uniform(4.51, 9.50), 2)
        else:
            crash_multiplier = round(random.uniform(9.51, 10.0), 2)

        if crash_multiplier >= target_multiplier:
            winnings = round(bet * target_multiplier)
            data["rbits"] = int(data.get("rbits", 0) or 0) + int(winnings)
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + int(winnings)
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "crash", bet, "won", winnings)
            await save_data(user_id, data)
            return await message.answer(
                f"🚀 <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ты успел выйти вовремя.</b>\n{gline()}\n"
                f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
                f"{E.fire} <b>Твоя цель:</b> x{target_multiplier}\n"
                f"{E.money} <b>Начислено:</b> {format_balance(winnings)} rBits\n"
                f"<blockquote>{E.lightning} Краш остановился на {crash_multiplier}x.</blockquote>"
            )

        data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + int(bet)
        data["played_games"] = int(data.get("played_games", 0) or 0) + 1
        push_game_history(data, "crash", bet, "lost", 0)
        await save_data(user_id, data)
        await message.answer(
            f"{E.boom} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ракета сорвалась раньше.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
            f"{E.fire} <b>Твоя цель:</b> x{target_multiplier}\n"
            f"<blockquote>{E.lightning} Краш остановился на {crash_multiplier}x.</blockquote>"
        )
    except Exception as e:
        await handle_error(message.from_user.username, e, message.from_user.id, 111)


@app_context.dp.message(F.text.lower().startswith("футбол"))
async def handle_football(message: Message):
    args = str(message.text or "").strip().split()
    if len(args) < 2:
        return await message.answer(
            f"{E.info} <b>Формат игры:</b> <code>футбол ставка [гол/мимо]</code>\n\n"
            f"<blockquote>Примеры: <code>футбол 5к</code>, <code>футбол 2к мимо</code>.</blockquote>"
        )

    user_id = str(message.from_user.id)
    await expire_inactive_games_for_user(user_id)
    data = await load_data(user_id)
    balance = int(data.get("rbits", 0) or 0)

    bet_arg = args[1].strip().lower()
    bet = balance if bet_arg == "все" else parse_bet_input(bet_arg)
    if bet < 10:
        return await message.answer(
            f"{E.info} <b>Минимальная ставка для футбола — 10 rBits.</b>"
        )
    if bet > balance:
        return await message.answer(
            f"{E.stop} <b>На балансе не хватает rBits для этой ставки.</b>"
        )

    data["rbits"] = balance - bet
    await save_data(user_id, data)

    chosen = None
    if len(args) >= 3:
        chosen_raw = args[2].strip().lower()
        if chosen_raw in ("гол", "gol", "goal"):
            chosen = "gol"
        elif chosen_raw in ("мимо", "mimo", "miss"):
            chosen = "mimo"

    if chosen:
        dice_msg = await message.answer_dice(emoji="⚽")
        await asyncio.sleep(3)
        outcome = "mimo" if int(dice_msg.dice.value) <= 2 else "gol"
        outcome_text = "Гол" if outcome == "gol" else "Мимо"

        data = await load_data(user_id)
        if outcome == chosen:
            multiplier = FOOTBALL_MULTIPLIERS[chosen]
            winnings = int(round(bet * multiplier))
            data["rbits"] = int(data.get("rbits", 0) or 0) + winnings
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + winnings
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            push_game_history(data, "football", bet, "won", winnings)
            await save_data(user_id, data)
            return await message.answer(
                f"{E.fire} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ставка зашла.</b>\n{gline()}\n"
                f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
                f"{E.dice} <b>Выбор:</b> {outcome_text}\n"
                f"{E.money} <b>Начислено:</b> x{FOOTBALL_MULTIPLIERS[chosen]} / {format_balance(winnings)} rBits\n"
                f"<blockquote>{E.lightning} Итог удара: {outcome_text}.</blockquote>"
            )

        data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
        data["played_games"] = int(data.get("played_games", 0) or 0) + 1
        push_game_history(data, "football", bet, "lost", 0)
        await save_data(user_id, data)
        return await message.answer(
            f"{E.boom} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ставка не сыграла.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
            f"{E.dice} <b>Выбор:</b> {'Мимо' if outcome == 'gol' else 'Гол'}\n"
            f"<blockquote>{E.lightning} Итог удара: {outcome_text}.</blockquote>"
        )

    game_id = secrets.token_hex(4)
    ACTIVE_FOOTBALL_GAMES[user_id] = touch_game({"game_id": game_id, "bet": int(bet)})
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"⚽ Гол - {FOOTBALL_MULTIPLIERS['gol']}x",
                    callback_data=f"football_play:{user_id}:{game_id}:gol",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"🥅 Мимо - {FOOTBALL_MULTIPLIERS['mimo']}x",
                    callback_data=f"football_play:{user_id}:{game_id}:mimo",
                )
            ],
            [
                InlineKeyboardButton(
                    text="❌ Отменить",
                    callback_data=f"football_cancel:{user_id}:{game_id}",
                )
            ],
        ]
    )
    await message.answer(
        f"⚽ <b>Футбол · выбери исход удара</b>\n{gline()}\n"
        f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits",
        reply_markup=kb,
    )


@app_context.dp.callback_query(F.data.startswith("football_play:"))
async def football_play(callback: CallbackQuery):
    try:
        _, owner_id, game_id, choice = str(callback.data or "").split(":")
    except Exception:
        return await callback.answer(
            "Некорректные данные.",
            show_alert=True,
        )

    if str(callback.from_user.id) != owner_id:
        return await callback.answer(
            "Это не твоя игра.",
            show_alert=True,
        )

    await expire_inactive_games_for_user(owner_id)
    current_game = ACTIVE_FOOTBALL_GAMES.get(owner_id)
    if not current_game or current_game.get("game_id") != game_id:
        return await callback.answer(
            "Игра уже недоступна.",
            show_alert=True,
        )

    bet = int(current_game.get("bet", 0) or 0)
    await callback.message.delete()
    dice_msg = await callback.message.answer_dice(emoji="⚽")
    await asyncio.sleep(3)
    outcome = "mimo" if int(dice_msg.dice.value) <= 2 else "gol"
    outcome_text = "Гол" if outcome == "gol" else "Мимо"

    data = await load_data(owner_id)
    if outcome == choice:
        multiplier = FOOTBALL_MULTIPLIERS[choice]
        winnings = int(round(bet * multiplier))
        data["rbits"] = int(data.get("rbits", 0) or 0) + winnings
        data["won_coins"] = int(data.get("won_coins", 0) or 0) + winnings
        data["played_games"] = int(data.get("played_games", 0) or 0) + 1
        push_game_history(data, "football", bet, "won", winnings)
        await save_data(owner_id, data)
        ACTIVE_FOOTBALL_GAMES.pop(owner_id, None)
        await callback.message.answer(
            f"{E.fire} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, удар зашёл.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
            f"{E.dice} <b>Выбор:</b> {outcome_text}\n"
            f"{E.money} <b>Начислено:</b> x{multiplier} / {format_balance(winnings)} rBits\n"
            f"<blockquote>{E.lightning} Итог удара: {outcome_text}.</blockquote>"
        )
        return await callback.answer()

    data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
    data["played_games"] = int(data.get("played_games", 0) or 0) + 1
    push_game_history(data, "football", bet, "lost", 0)
    await save_data(owner_id, data)
    ACTIVE_FOOTBALL_GAMES.pop(owner_id, None)
    await callback.message.answer(
        f"{E.boom} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, мяч ушёл не туда.</b>\n{gline()}\n"
        f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
        f"{E.dice} <b>Выбор:</b> {'Мимо' if outcome == 'gol' else 'Гол'}\n"
        f"<blockquote>{E.lightning} Итог удара: {outcome_text}.</blockquote>"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("football_cancel:"))
async def football_cancel(callback: CallbackQuery):
    try:
        _, owner_id, game_id = str(callback.data or "").split(":")
    except Exception:
        return await callback.answer()

    if str(callback.from_user.id) != owner_id:
        return await callback.answer(
            "Это не твоя игра.",
            show_alert=True,
        )

    await expire_inactive_games_for_user(owner_id)
    current_game = ACTIVE_FOOTBALL_GAMES.get(owner_id)
    if not current_game or current_game.get("game_id") != game_id:
        return await callback.answer(
            "Игра уже недоступна.",
            show_alert=True,
        )

    bet = int(current_game.get("bet", 0) or 0)
    data = await load_data(owner_id)
    data["rbits"] = int(data.get("rbits", 0) or 0) + bet
    push_game_history(data, "football", bet, "cancelled", 0)
    await save_data(owner_id, data)
    ACTIVE_FOOTBALL_GAMES.pop(owner_id, None)
    await callback.message.edit_text(
        f"{E.no} <b>Игра отменена.</b>\n\n<blockquote>{E.money} Ставка {format_balance(bet)} rBits возвращена на баланс.</blockquote>"
    )
    await callback.answer()


@app_context.dp.message(F.text.lower().startswith("очко"))
async def handle_ochko(message: Message):
    args = str(message.text or "").strip().split()
    if len(args) < 2:
        return await message.answer(
            f"{E.info} <b>Формат игры:</b> <code>очко ставка</code>\n\n"
            f"<blockquote>Примеры: <code>очко 10к</code>, <code>очко все</code>.</blockquote>"
        )

    user_id = str(message.from_user.id)
    await expire_inactive_games_for_user(user_id)
    data = await load_data(user_id)
    if not data:
        await create_user_data(user_id)
        data = await load_data(user_id)

    existing_game_id = next(
        (
            gid
            for gid, game in OCHKO_GAMES.items()
            if str(game.get("owner_id")) == user_id and game.get("state") == "playing"
        ),
        None,
    )
    if existing_game_id:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{E.right_side} Продолжить игру",
                        callback_data=f"gres:{user_id}:ochko:{existing_game_id}",
                    )
                ]
            ]
        )
        return await message.answer(
            f"{E.info} <b>У тебя уже есть активная игра «Очко».</b>\n\n"
            f"<blockquote>Продолжи её по кнопке ниже.</blockquote>",
            reply_markup=kb,
        )

    balance = int(data.get("rbits", 0) or 0)
    bet_arg = args[1].strip().lower()
    bet = balance if bet_arg in {"все", "всё"} else parse_bet_input(bet_arg)
    if bet < 10:
        return await message.answer(
            f"{E.info} <b>Минимальная ставка для «Очко» — 10 rBits.</b>"
        )
    if bet > balance:
        return await message.answer(
            f"{E.stop} <b>На балансе не хватает rBits для этой ставки.</b>"
        )

    data["rbits"] = balance - bet
    await save_data(user_id, data)

    game_id = secrets.token_hex(4)
    game = touch_game(
        {
            "game_id": game_id,
            "owner_id": user_id,
            "bet": int(bet),
            "deck": [],
            "player": [],
            "dealer": [],
            "state": "pending",
        }
    )
    OCHKO_GAMES[game_id] = game

    await message.answer(
        f"{E.card} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, начать игру «Очко»?</b>\n{gline()}\n"
        f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n\n"
        f"<blockquote>{E.info} После начала игры отменить её уже нельзя.</blockquote>",
        reply_markup=build_ochko_confirm_keyboard(user_id, game_id),
    )


@app_context.dp.callback_query(F.data.startswith("ochko:"))
async def handle_ochko_callback(callback: CallbackQuery):
    try:
        _, action, owner_id, game_id = str(callback.data or "").split(":")
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)

    if str(callback.from_user.id) != owner_id:
        return await callback.answer("Это не твоя игра.", show_alert=True)

    lock = get_ochko_lock(owner_id)
    async with lock:
        await expire_inactive_games_for_user(owner_id)
        game = OCHKO_GAMES.get(game_id)
        if not game or str(game.get("owner_id")) != owner_id:
            return await callback.answer("Игра уже недоступна.", show_alert=True)

        bet = int(game.get("bet", 0) or 0)
        data = await load_data(owner_id)
        player_link = await gsname(callback.from_user.first_name, callback.from_user.id)

        if action == "cancel":
            if str(game.get("state") or "") != "pending":
                return await callback.answer(
                    "После начала игры отмена недоступна.", show_alert=True
                )
            data["rbits"] = int(data.get("rbits", 0) or 0) + bet
            push_game_history(data, "ochko", bet, "cancelled", 0)
            await save_data(owner_id, data)
            OCHKO_GAMES.pop(game_id, None)
            await callback.message.edit_text(
                f"{E.no} <b>Игра отменена.</b>\n\n"
                f"<blockquote>{E.money} Ставка возвращена: {format_balance(bet)} rBits</blockquote>"
            )
            return await callback.answer()

        if action == "start":
            if str(game.get("state") or "") != "pending":
                return await callback.answer("Игра уже начата.", show_alert=True)

            deck = make_ochko_deck()
            player_cards = [draw_ochko_card(deck), draw_ochko_card(deck)]
            dealer_cards = [draw_ochko_card(deck), draw_ochko_card(deck)]
            game["deck"] = deck
            game["player"] = player_cards
            game["dealer"] = dealer_cards
            game["state"] = "playing"
            touch_game(game)

            player_value = ochko_hand_value(player_cards)
            if player_value == 21:
                outcome, payout, player_value, dealer_value = resolve_ochko_outcome(
                    game
                )
                if outcome == "win":
                    data["rbits"] = int(data.get("rbits", 0) or 0) + payout
                    data["won_coins"] = int(data.get("won_coins", 0) or 0) + payout
                    data["played_games"] = int(data.get("played_games", 0) or 0) + 1
                    push_game_history(data, "ochko", bet, "won", payout)
                elif outcome == "lose":
                    data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
                    data["played_games"] = int(data.get("played_games", 0) or 0) + 1
                    push_game_history(data, "ochko", bet, "lost", 0)
                else:
                    data["rbits"] = int(data.get("rbits", 0) or 0) + bet
                    push_game_history(data, "ochko", bet, "cancelled", 0)
                await save_data(owner_id, data)
                OCHKO_GAMES.pop(game_id, None)
                await callback.message.edit_text(
                    render_ochko_text(
                        player_link,
                        game,
                        reveal_dealer=True,
                        footer=build_ochko_result_footer(
                            outcome, payout, player_value, dealer_value
                        ),
                    )
                )
                return await callback.answer()

            await callback.message.edit_text(
                render_ochko_text(
                    player_link,
                    game,
                    reveal_dealer=False,
                    footer=f"{E.info} <b>Выбери действие:</b> взять карту или остановиться.",
                ),
                reply_markup=build_ochko_keyboard(owner_id, game_id),
            )
            return await callback.answer()

        if action == "hit":
            player_cards = list(game.get("player", []))
            deck = list(game.get("deck", []))
            player_cards.append(draw_ochko_card(deck))
            game["player"] = player_cards
            game["deck"] = deck
            touch_game(game)

            player_value = ochko_hand_value(player_cards)
            if player_value > 21:
                outcome, payout, player_value, dealer_value = resolve_ochko_outcome(
                    game
                )
                data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
                data["played_games"] = int(data.get("played_games", 0) or 0) + 1
                push_game_history(data, "ochko", bet, "lost", 0)
                await save_data(owner_id, data)
                OCHKO_GAMES.pop(game_id, None)
                await callback.message.edit_text(
                    render_ochko_text(
                        player_link,
                        game,
                        reveal_dealer=True,
                        footer=build_ochko_result_footer(
                            outcome, payout, player_value, dealer_value
                        ),
                    )
                )
                return await callback.answer()

            await callback.message.edit_text(
                render_ochko_text(
                    player_link,
                    game,
                    reveal_dealer=False,
                    footer=f"{E.info} <b>Выбери следующее действие.</b>",
                ),
                reply_markup=build_ochko_keyboard(owner_id, game_id),
            )
            return await callback.answer()

        if action == "stand":
            outcome, payout, player_value, dealer_value = resolve_ochko_outcome(game)
            if outcome == "win":
                data["rbits"] = int(data.get("rbits", 0) or 0) + payout
                data["won_coins"] = int(data.get("won_coins", 0) or 0) + payout
                data["played_games"] = int(data.get("played_games", 0) or 0) + 1
                push_game_history(data, "ochko", bet, "won", payout)
            elif outcome == "lose":
                data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
                data["played_games"] = int(data.get("played_games", 0) or 0) + 1
                push_game_history(data, "ochko", bet, "lost", 0)
            else:
                data["rbits"] = int(data.get("rbits", 0) or 0) + bet
                push_game_history(data, "ochko", bet, "cancelled", 0)
            await save_data(owner_id, data)
            OCHKO_GAMES.pop(game_id, None)
            await callback.message.edit_text(
                render_ochko_text(
                    player_link,
                    game,
                    reveal_dealer=True,
                    footer=build_ochko_result_footer(
                        outcome, payout, player_value, dealer_value
                    ),
                )
            )
            return await callback.answer()

        await callback.answer("Неизвестное действие.", show_alert=True)


@app_context.dp.message(
    F.text.lower().in_(["история", "история игр", "/history", "/history@griskbot"])
)
async def cmd_game_history(message: Message):
    uid = str(message.from_user.id)
    _, _, text, kb = await build_recent_games_payload(uid)
    await message.reply(text, reply_markup=kb)


@app_context.dp.callback_query(F.data == "history_noop")
async def history_noop(callback: CallbackQuery):
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("ghome:"))
async def cb_games_home(callback: CallbackQuery):
    parts = str(callback.data or "").split(":")
    if len(parts) != 2:
        return await callback.answer()

    uid = parts[1]
    if str(callback.from_user.id) != uid:
        return await callback.answer("Это не твоя кнопка.", show_alert=True)

    _, _, text, kb = await build_recent_games_payload(uid)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("ghist:"))
async def cb_games_history(callback: CallbackQuery):
    parts = str(callback.data or "").split(":")
    if len(parts) != 3:
        return await callback.answer()

    uid = parts[1]
    if str(callback.from_user.id) != uid:
        return await callback.answer("Это не твоя кнопка.", show_alert=True)

    try:
        page = int(parts[2])
    except Exception:
        page = 1

    data = await ensure_user_data_exists(uid)
    history = data.get("games_history", [])
    if not isinstance(history, list):
        history = []

    total_pages = max(1, math.ceil(len(history) / GAME_HISTORY_PAGE_SIZE))
    page = max(1, min(page, total_pages))
    player_name = await gsname(callback.from_user.first_name, callback.from_user.id)
    text = render_history_page_text(player_name, history, page)
    kb = build_history_keyboard(uid, page, total_pages)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("gstat:"))
async def cb_games_stats(callback: CallbackQuery):
    parts = str(callback.data or "").split(":")
    if len(parts) != 2:
        return await callback.answer()

    uid = parts[1]
    if str(callback.from_user.id) != uid:
        return await callback.answer("Это не твоя кнопка.", show_alert=True)

    data = await ensure_user_data_exists(uid)
    history = data.get("games_history", [])
    if not isinstance(history, list):
        history = []

    player_name = await gsname(callback.from_user.first_name, callback.from_user.id)
    text = render_stats_text(player_name, history)
    kb = build_stats_keyboard(uid)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("gres:"))
async def cb_resume_game(callback: CallbackQuery):
    parts = str(callback.data or "").split(":")
    if len(parts) != 4:
        return await callback.answer()

    _, uid, game_kind, game_id = parts
    if str(callback.from_user.id) != uid:
        return await callback.answer("Это не твоя кнопка.", show_alert=True)

    await expire_inactive_games_for_user(uid)

    if game_kind == "gold":
        data = await ensure_user_data_exists(uid)
        game = data.get("gold_game")
        if not isinstance(game, dict) or game.get("state") != "playing":
            return await callback.answer("Игра уже завершена.", show_alert=True)
        await callback.message.edit_text(
            await render_gold_game_text(callback.from_user.id, game),
            reply_markup=build_gold_keyboard(
                callback.from_user.id, int(game.get("current_level", 0) or 0)
            ),
        )
        return await callback.answer()

    if game_kind == "tower":
        data = await ensure_user_data_exists(uid)
        tower = data.get("tower")
        if not isinstance(tower, dict) or tower.get("state") != "playing":
            return await callback.answer("Игра уже завершена.", show_alert=True)
        await callback.message.edit_text(
            build_tower_status_text(
                await gsname(callback.from_user.first_name, callback.from_user.id),
                tower,
            ),
            reply_markup=build_tower_keyboard(callback.from_user.id, tower),
        )
        return await callback.answer()

    if game_kind == "diamond":
        state = get_diamond_state(game_id)
        if not state or str(state.get("uid")) != uid or state.get("state") != "playing":
            return await callback.answer("Игра уже завершена.", show_alert=True)

        if int(state.get("level", 0) or 0) <= 0:
            text = (
                f"{E.diamond} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, игра началась.</b>\n{gline()}\n"
                f"{E.flying_money} <b>Ставка:</b> {format_balance(state['bet'])} rBits\n"
                f"{E.bomb} <b>Мин в ряду:</b> {state['mines_amount']}\n"
                f"{E.up_trend} <b>Ряд:</b> 1/{DIAMOND_ROWS}\n"
                f"{E.money} <b>Следующий множитель:</b> x{round(calc_diamond_next_multiplier(state), 2)}"
            )
        else:
            total_multiplier = diamond_total_multiplier(state)
            current_prize = int(round(int(state.get("bet", 0) or 0) * total_multiplier))
            text = (
                f"{E.diamonds} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, продолжаем подъём.</b>\n{gline()}\n"
                f"{E.flying_money} <b>Ставка:</b> {format_balance(state['bet'])} rBits\n"
                f"{E.bomb} <b>Мин в ряду:</b> {state['mines_amount']}\n"
                f"{E.money} <b>Текущий выигрыш:</b> {format_balance(current_prize)} rBits\n"
                f"{E.fire} <b>Текущий множитель:</b> x{round(total_multiplier, 2)}\n"
                f"{E.up_trend} <b>Ряд:</b> {state['level'] + 1}/{DIAMOND_ROWS}"
            )
        await callback.message.edit_text(
            text, reply_markup=build_diamonds_keyboard(game_id)
        )
        return await callback.answer()

    if game_kind == "mines":
        game = MINES_GAMES.get(game_id)
        if not game or str(game.get("owner")) != uid or game.get("state") != "playing":
            return await callback.answer("Игра уже завершена.", show_alert=True)

        bet = int(game.get("bet", 0) or 0)
        mines_count = int(game.get("mines_count", 1) or 1)
        opened = len(game.get("opened", []))
        multipliers = get_mines_multipliers(mines_count)
        idx = opened if opened < len(multipliers) else len(multipliers) - 1
        potential = round(bet * multipliers[idx])
        text = (
            f"{E.bomb} <b>Мины продолжаются.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
            f"{E.money} <b>Если забрать сейчас:</b> {format_balance(potential)} rBits\n"
            f"{E.fire} <b>Текущий множитель:</b> x{round(multipliers[idx], 2)}\n"
            f"{E.tnt} <b>Мин на поле:</b> {mines_count}"
        )
        await callback.message.edit_text(
            text, reply_markup=build_mines_keyboard(game_id)
        )
        return await callback.answer()

    if game_kind == "football":
        current_game = ACTIVE_FOOTBALL_GAMES.get(uid)
        if not current_game or str(current_game.get("game_id")) != game_id:
            return await callback.answer("Игра уже завершена.", show_alert=True)

        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"⚽ Гол - {FOOTBALL_MULTIPLIERS['gol']}x",
                        callback_data=f"football_play:{uid}:{game_id}:gol",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"🥅 Мимо - {FOOTBALL_MULTIPLIERS['mimo']}x",
                        callback_data=f"football_play:{uid}:{game_id}:mimo",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="❌ Отменить",
                        callback_data=f"football_cancel:{uid}:{game_id}",
                    )
                ],
            ]
        )
        await callback.message.edit_text(
            f"⚽ <b>Футбол · выбери исход удара</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(current_game['bet'])} rBits",
            reply_markup=kb,
        )
        return await callback.answer()

    if game_kind == "ochko":
        game = OCHKO_GAMES.get(game_id)
        if (
            not game
            or str(game.get("owner_id")) != uid
            or game.get("state") != "playing"
        ):
            return await callback.answer("Игра уже завершена.", show_alert=True)

        await callback.message.edit_text(
            render_ochko_text(
                await gsname(callback.from_user.first_name, callback.from_user.id),
                game,
                reveal_dealer=False,
                footer=f"{E.info} <b>Выбери действие:</b> взять карту, остановиться или отменить игру.",
            ),
            reply_markup=build_ochko_keyboard(uid, game_id),
        )
        return await callback.answer()

    await callback.answer()


@app_context.dp.message(F.text.lower().startswith("баск"))
async def handle_basketball(message: Message):
    args = str(message.text or "").strip().split()
    if len(args) < 2:
        return await message.answer(
            f"{E.info} <b>Формат игры:</b> <code>баскет ставка [гол/мимо]</code>\n\n"
            f"<blockquote>Примеры: <code>баскет 5к</code>, <code>баскет 2к мимо</code>.</blockquote>"
        )

    user_id = str(message.from_user.id)
    await expire_inactive_games_for_user(user_id)
    data = await load_data(user_id)
    balance = int(data.get("rbits", 0) or 0)

    bet_arg = args[1].strip().lower()
    bet = balance if bet_arg == "все" else parse_bet_input(bet_arg)
    if bet < 10:
        return await message.answer(
            f"{E.info} <b>Минимальная ставка для баскета — 10 rBits.</b>"
        )
    if bet > balance:
        return await message.answer(
            f"{E.stop} <b>На балансе не хватает rBits для этой ставки.</b>"
        )

    data["rbits"] = balance - bet
    await save_data(user_id, data)

    chosen = None
    if len(args) >= 3:
        chosen_raw = args[2].strip().lower()
        if chosen_raw in ("гол", "gol", "goal"):
            chosen = "gol"
        elif chosen_raw in ("мимо", "mimo", "miss"):
            chosen = "mimo"

    if chosen:
        dice_msg = await message.answer_dice(emoji="🏀")
        result = int(dice_msg.dice.value)
        outcome = "gol" if result in (4, 5) else "mimo"
        outcome_text = "Гол" if outcome == "gol" else "Мимо"

        data = await load_data(user_id)
        if outcome == chosen:
            multiplier = 2.4 if chosen == "gol" else 1.6
            winnings = int(round(bet * multiplier))
            data["rbits"] = int(data.get("rbits", 0) or 0) + winnings
            data["won_coins"] = int(data.get("won_coins", 0) or 0) + winnings
            data["played_games"] = int(data.get("played_games", 0) or 0) + 1
            await save_data(user_id, data)
            return await message.answer(
                f"🏀 <b>{await gsname(message.from_user.first_name, message.from_user.id)}, бросок зашёл.</b>\n{gline()}\n"
                f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
                f"{E.dice} <b>Выбор:</b> {outcome_text}\n"
                f"{E.money} <b>Начислено:</b> x{multiplier} / {format_balance(winnings)} rBits\n"
                f"<blockquote>{E.lightning} Итог броска: {outcome_text}.</blockquote>"
            )

        data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
        data["played_games"] = int(data.get("played_games", 0) or 0) + 1
        await save_data(user_id, data)
        return await message.answer(
            f"{E.boom} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, бросок не дал нужный исход.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
            f"{E.dice} <b>Выбор:</b> {'Мимо' if outcome == 'gol' else 'Гол'}\n"
            f"<blockquote>{E.lightning} Итог броска: {outcome_text}.</blockquote>"
        )

    game_id = secrets.token_hex(4)
    ACTIVE_COIN_GAMES[user_id] = touch_game(
        {"game_id": game_id, "bet": int(bet), "kind": "basket"}
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🏀 Гол - 2.4x",
                    callback_data=f"basket_play:{user_id}:{game_id}:gol",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🥅 Мимо - 1.6x",
                    callback_data=f"basket_play:{user_id}:{game_id}:mimo",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{E.no} Отменить",
                    callback_data=f"basket_cancel:{user_id}:{game_id}",
                )
            ],
        ]
    )
    await message.answer(
        f"🏀 <b>Баскет · выбери исход броска</b>\n{gline()}\n"
        f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits",
        reply_markup=kb,
    )


@app_context.dp.callback_query(F.data.startswith("basket_play:"))
async def basket_play(callback: CallbackQuery):
    try:
        _, owner_id, game_id, choice = str(callback.data or "").split(":")
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)

    if str(callback.from_user.id) != owner_id:
        return await callback.answer("Это не твоя игра.", show_alert=True)

    await expire_inactive_games_for_user(owner_id)
    current_game = ACTIVE_COIN_GAMES.get(owner_id)
    if (
        not current_game
        or current_game.get("game_id") != game_id
        or current_game.get("kind") != "basket"
    ):
        return await callback.answer("Игра уже недоступна.", show_alert=True)

    bet = int(current_game.get("bet", 0) or 0)
    await callback.message.delete()
    dice_msg = await callback.message.answer_dice(emoji="🏀")
    result = int(dice_msg.dice.value)
    await asyncio.sleep(3)
    outcome = "gol" if result in (4, 5) else "mimo"
    outcome_text = "Гол" if outcome == "gol" else "Мимо"

    data = await load_data(owner_id)
    if outcome == choice:
        multiplier = 2.4 if choice == "gol" else 1.6
        winnings = int(round(bet * multiplier))
        data["rbits"] = int(data.get("rbits", 0) or 0) + winnings
        data["won_coins"] = int(data.get("won_coins", 0) or 0) + winnings
        data["played_games"] = int(data.get("played_games", 0) or 0) + 1
        await save_data(owner_id, data)
        ACTIVE_COIN_GAMES.pop(owner_id, None)
        await callback.message.answer(
            f"🏀 <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ставка зашла.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
            f"{E.dice} <b>Выбор:</b> {outcome_text}\n"
            f"{E.money} <b>Начислено:</b> x{multiplier} / {format_balance(winnings)} rBits\n"
            f"<blockquote>{E.lightning} Итог броска: {outcome_text}.</blockquote>"
        )
        return await callback.answer()

    data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
    data["played_games"] = int(data.get("played_games", 0) or 0) + 1
    await save_data(owner_id, data)
    ACTIVE_COIN_GAMES.pop(owner_id, None)
    await callback.message.answer(
        f"{E.boom} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ставка не сыграла.</b>\n{gline()}\n"
        f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
        f"{E.dice} <b>Выбор:</b> {'Мимо' if outcome == 'gol' else 'Гол'}\n"
        f"<blockquote>{E.lightning} Итог броска: {outcome_text}.</blockquote>"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("basket_cancel:"))
async def basket_cancel(callback: CallbackQuery):
    try:
        _, owner_id, game_id = str(callback.data or "").split(":")
    except Exception:
        return await callback.answer()

    if str(callback.from_user.id) != owner_id:
        return await callback.answer("Это не твоя игра.", show_alert=True)

    await expire_inactive_games_for_user(owner_id)
    current_game = ACTIVE_COIN_GAMES.get(owner_id)
    if (
        not current_game
        or current_game.get("game_id") != game_id
        or current_game.get("kind") != "basket"
    ):
        return await callback.answer("Игра уже недоступна.", show_alert=True)

    bet = int(current_game.get("bet", 0) or 0)
    data = await load_data(owner_id)
    data["rbits"] = int(data.get("rbits", 0) or 0) + bet
    await save_data(owner_id, data)
    ACTIVE_COIN_GAMES.pop(owner_id, None)
    await callback.message.edit_text(
        f"{E.no} <b>Игра отменена.</b>\n\n<blockquote>{E.money} Ставка {format_balance(bet)} rBits возвращена на баланс.</blockquote>"
    )
    await callback.answer()


@app_context.dp.message(F.text.lower().startswith("дартс"))
async def start_darts(message: Message):
    parts = str(message.text or "").strip().split()
    if len(parts) < 2:
        return await message.answer(
            f"{E.info} <b>Формат игры:</b> <code>дартс ставка [тип]</code>\n\n"
            f"<blockquote>Примеры: <code>дартс 1к</code>, <code>дартс 1к красное</code>, <code>дартс 5к мимо</code>.</blockquote>"
        )

    user_id = str(message.from_user.id)
    data = await load_data(user_id)
    balance = int(data.get("rbits", 0) or 0)

    bet_arg = parts[1].strip().lower()
    bet = balance if bet_arg == "все" else parse_bet_input(bet_arg)

    target_aliases = {
        "к": "red",
        "красное": "red",
        "красный": "red",
        "б": "white",
        "белое": "white",
        "белый": "white",
        "центр": "center",
        "мимо": "miss",
    }
    if bet < 10:
        return await message.answer(
            f"{E.info} <b>Минимальная ставка для дартса — 10 rBits.</b>"
        )
    if bet > balance:
        return await message.answer(
            f"{E.stop} <b>На балансе не хватает rBits для этой ставки.</b>"
        )

    target = None
    if len(parts) >= 3:
        target_raw = parts[2].strip().lower()
        target = target_aliases.get(target_raw)
        if not target:
            return await message.answer(
                f"{E.no} <b>Не удалось понять тип ставки.</b>\n\n<blockquote>Доступно: красное, белое, центр, мимо.</blockquote>"
            )

    data["rbits"] = balance - bet
    await save_data(user_id, data)

    if not target:
        game_id = secrets.token_hex(4)
        ACTIVE_DARTS_GAMES[user_id] = touch_game({"game_id": game_id, "bet": int(bet)})
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{E.darts} Красное - 1.94x",
                        callback_data=f"darts_play:{user_id}:{game_id}:red",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"{E.question} Белое - 2.9x",
                        callback_data=f"darts_play:{user_id}:{game_id}:white",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"{E.bangbang} Центр - 5.8x",
                        callback_data=f"darts_play:{user_id}:{game_id}:center",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"{E.no} Мимо - 5.8x",
                        callback_data=f"darts_play:{user_id}:{game_id}:miss",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"{E.stop2} Отменить",
                        callback_data=f"darts_cancel:{user_id}:{game_id}",
                    )
                ],
            ]
        )
        return await message.answer(
            f"{E.darts} <b>Дартс • выбери исход броска</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits",
            reply_markup=kb,
        )

    dart_message = await message.answer_dice(emoji="🎯")
    await asyncio.sleep(3)
    result = int(dart_message.dice.value)

    if result == 1:
        outcome = "miss"
        outcome_text = "Мимо"
    elif result in (2, 4):
        outcome = "red"
        outcome_text = "Красное"
    elif result == 6:
        outcome = "center"
        outcome_text = "Центр"
    else:
        outcome = "white"
        outcome_text = "Белое"

    multipliers = {
        "red": 1.94,
        "white": 2.9,
        "center": 5.8,
        "miss": 5.8,
    }

    win = False
    multiplier = 0.0
    if target == "red" and outcome in {"red", "center"}:
        win = True
        multiplier = multipliers["red"]
    elif target == "white" and outcome == "white":
        win = True
        multiplier = multipliers["white"]
    elif target == "center" and outcome == "center":
        win = True
        multiplier = multipliers["center"]
    elif target == "miss" and outcome == "miss":
        win = True
        multiplier = multipliers["miss"]

    display_target = {
        "red": "Красное",
        "white": "Белое",
        "center": "Центр",
        "miss": "Мимо",
    }[target]

    data = await load_data(user_id)
    if win:
        winnings = int(round(bet * multiplier))
        data["rbits"] = int(data.get("rbits", 0) or 0) + winnings
        data["won_coins"] = int(data.get("won_coins", 0) or 0) + winnings
        data["played_games"] = int(data.get("played_games", 0) or 0) + 1
        await save_data(user_id, data)
        return await message.answer(
            f"{E.congrats} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ставка зашла.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
            f"{E.darts} <b>Выбор:</b> {display_target}\n"
            f"{E.money} <b>Начислено:</b> x{multiplier} / {format_balance(winnings)} rBits\n"
            f"<blockquote>{E.lightning} Выпало: {outcome_text}.</blockquote>"
        )

    data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
    data["played_games"] = int(data.get("played_games", 0) or 0) + 1
    await save_data(user_id, data)
    await message.answer(
        f"{E.no} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ставка не сыграла.</b>\n{gline()}\n"
        f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
        f"{E.darts} <b>Выбор:</b> {display_target}\n"
        f"<blockquote>{E.lightning} Выпало: {outcome_text}.</blockquote>"
    )


@app_context.dp.callback_query(F.data.startswith("darts_play:"))
async def darts_play(callback: CallbackQuery):
    try:
        _, owner_id, game_id, target = str(callback.data or "").split(":")
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)

    if str(callback.from_user.id) != owner_id:
        return await callback.answer("Это не твоя игра.", show_alert=True)

    await expire_inactive_games_for_user(owner_id)
    current_game = ACTIVE_DARTS_GAMES.get(owner_id)
    if not current_game or current_game.get("game_id") != game_id:
        return await callback.answer("Игра уже недоступна.", show_alert=True)

    bet = int(current_game.get("bet", 0) or 0)
    await callback.message.delete()
    dart_message = await callback.message.answer_dice(emoji="🎯")
    await asyncio.sleep(3)
    result = int(dart_message.dice.value)

    if result == 1:
        outcome = "miss"
        outcome_text = "Мимо"
    elif result in (2, 4):
        outcome = "red"
        outcome_text = "Красное"
    elif result == 6:
        outcome = "center"
        outcome_text = "Центр"
    else:
        outcome = "white"
        outcome_text = "Белое"

    multipliers = {"red": 1.94, "white": 2.9, "center": 5.8, "miss": 5.8}
    display_target = {
        "red": "Красное",
        "white": "Белое",
        "center": "Центр",
        "miss": "Мимо",
    }[target]

    win = False
    multiplier = 0.0
    if target == "red" and outcome in {"red", "center"}:
        win = True
        multiplier = multipliers["red"]
    elif target == "white" and outcome == "white":
        win = True
        multiplier = multipliers["white"]
    elif target == "center" and outcome == "center":
        win = True
        multiplier = multipliers["center"]
    elif target == "miss" and outcome == "miss":
        win = True
        multiplier = multipliers["miss"]

    data = await load_data(owner_id)
    if win:
        winnings = int(round(bet * multiplier))
        data["rbits"] = int(data.get("rbits", 0) or 0) + winnings
        data["won_coins"] = int(data.get("won_coins", 0) or 0) + winnings
        data["played_games"] = int(data.get("played_games", 0) or 0) + 1
        await save_data(owner_id, data)
        ACTIVE_DARTS_GAMES.pop(owner_id, None)
        await callback.message.answer(
            f"{E.congrats} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ставка зашла.</b>\n{gline()}\n"
            f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
            f"{E.darts} <b>Выбор:</b> {display_target}\n"
            f"{E.money} <b>Начислено:</b> x{multiplier} / {format_balance(winnings)} rBits\n"
            f"<blockquote>{E.lightning} Выпало: {outcome_text}.</blockquote>"
        )
        return await callback.answer()

    data["lost_coins"] = int(data.get("lost_coins", 0) or 0) + bet
    data["played_games"] = int(data.get("played_games", 0) or 0) + 1
    await save_data(owner_id, data)
    ACTIVE_DARTS_GAMES.pop(owner_id, None)
    await callback.message.answer(
        f"{E.no} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ставка не сыграла.</b>\n{gline()}\n"
        f"{E.flying_money} <b>Ставка:</b> {format_balance(bet)} rBits\n"
        f"{E.darts} <b>Выбор:</b> {display_target}\n"
        f"<blockquote>{E.lightning} Выпало: {outcome_text}.</blockquote>"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("darts_cancel:"))
async def darts_cancel(callback: CallbackQuery):
    try:
        _, owner_id, game_id = str(callback.data or "").split(":")
    except Exception:
        return await callback.answer()

    if str(callback.from_user.id) != owner_id:
        return await callback.answer("Это не твоя игра.", show_alert=True)

    await expire_inactive_games_for_user(owner_id)
    current_game = ACTIVE_DARTS_GAMES.get(owner_id)
    if not current_game or current_game.get("game_id") != game_id:
        return await callback.answer("Игра уже недоступна.", show_alert=True)

    bet = int(current_game.get("bet", 0) or 0)
    data = await load_data(owner_id)
    data["rbits"] = int(data.get("rbits", 0) or 0) + bet
    await save_data(owner_id, data)
    ACTIVE_DARTS_GAMES.pop(owner_id, None)
    await callback.message.edit_text(
        f"{E.no} <b>Игра отменена.</b>\n\n<blockquote>{E.money} Ставка {format_balance(bet)} rBits возвращена на баланс.</blockquote>"
    )
    await callback.answer()


@app_context.dp.message(F.text.in_(["/referrals", "реф", "ref", "/referrals@griskbot"]))
async def referrals_info(message: Message):
    user_id = message.from_user.id
    data = await load_data(user_id)
    if not data:
        await create_user_data(user_id)
        data = await load_data(user_id)

    count = int(data.get("referrals", data.get("refferals", 0)) or 0)
    total_reward = count * REFERRAL_REWARD
    link = build_referral_link(user_id)

    await message.reply(
        f"{E.people} <b>Приглашай друзей и получай награды.</b>\n{gline()}\n"
        f"{E.link} <b>Твоя ссылка:</b>\n<code>{link}</code>\n\n"
        f"{E.money} <b>Начислено всего:</b> {format_balance(total_reward)} rBits\n"
        f"{E.gift} <b>Награда за одного друга:</b> {REFERRAL_REWARD} rBits\n"
        f"{E.person} <b>Активировано приглашений:</b> {count}\n\n"
        f"<blockquote>{E.info} Бонус засчитывается только при первом запуске бота новым пользователем по твоей ссылке.</blockquote>",
        disable_web_page_preview=True,
    )


def build_check_panel_markup(user_id: int, unlocked: bool) -> InlineKeyboardMarkup:
    rows = []
    if unlocked:
        rows.append(
            [
                InlineKeyboardButton(
                    text="✍️ Как создать чек",
                    callback_data=f"check_help_create:{user_id}",
                ),
                InlineKeyboardButton(
                    text=f"{E.opened_folder} Мои чеки",
                    callback_data=f"check_panel_my:{user_id}",
                ),
            ]
        )
    else:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🔓 Открыть чеки за {format_balance(CHECK_UNLOCK_PRICE)} rBits",
                    callback_data=f"buy_check_unlock:{user_id}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def show_check_panel(message: Message):
    data = await load_data(message.from_user.id)
    unlocked = bool(data.get("check_unlocked", False))
    status_text = "доступ открыт" if unlocked else "доступ закрыт"
    hint_text = (
        "Создание: /check сумма количество"
        if unlocked
        else "Сначала открой доступ к созданию чеков."
    )
    await message.answer(
        f"{E.bill} <b>Раздел чеков</b>\n{gline()}\n"
        f"{E.key} <b>Статус:</b> {status_text}\n"
        f"{E.todo} <b>Как использовать:</b> {hint_text}\n\n"
        f"<blockquote>{E.info} После перехода по ссылке получатель сам подтверждает получение через кнопку.</blockquote>",
        reply_markup=build_check_panel_markup(message.from_user.id, unlocked),
    )


@app_context.dp.message(Command("check"))
async def cmd_check(message: Message, command: CommandObject):
    args = (command.args or "").split()
    if not args:
        return await show_check_panel(message)

    if len(args) != 2:
        return await message.answer(
            f"{E.info} <b>Используй формат:</b> <code>/check сумма количество</code>"
        )

    user_id = str(message.from_user.id)
    data = await load_data(user_id)
    if not bool(data.get("check_unlocked", False)):
        return await message.answer(
            f"{E.locked} <b>Создание чеков пока закрыто.</b>\n\n"
            f"<blockquote>Открой доступ в панели /check за {format_balance(CHECK_UNLOCK_PRICE)} rBits.</blockquote>",
            reply_markup=build_check_panel_markup(message.from_user.id, False),
        )

    amount = parse_bet_input(args[0])
    try:
        count = int(args[1])
    except Exception:
        count = 0

    if amount <= 0 or count <= 0 or count > 100:
        return await message.answer(
            f"{E.no} <b>Проверь сумму и количество.</b>\n\n<blockquote>Количество можно указать от 1 до 100.</blockquote>"
        )

    total = amount * count
    if data.get("rbits", 0) < total:
        return await message.answer(
            f"{E.stop} <b>Недостаточно rBits.</b>\n\n"
            f"<blockquote>{E.money} Для чека нужно {format_balance(total)} rBits.</blockquote>"
        )

    code = new_check_code()
    check = {
        "code": code,
        "creator_id": user_id,
        "per_user": amount,
        "remaining": count,
        "claimed": [],
        "password": None,
        "created_at": int(datetime.now().timestamp()),
        "total_count": count,
    }

    data["rbits"] = data.get("rbits", 0) - total
    await save_data(user_id, data)
    save_check(code, check)

    await message.answer(
        f"{E.tada} <b>Чек создан.</b>\n{gline()}\n"
        f"{E.money} <b>На одного:</b> {format_balance(amount)} rBits\n"
        f"{E.people} <b>Активаций:</b> {count}\n"
        f"{E.out} <b>Списано:</b> {format_balance(total)} rBits\n"
        f"{E.link} <b>Ссылка:</b>\n<code>{build_check_link(code)}</code>",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="💰 Получить чек",
                        url=build_check_link(code),
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"{E.opened_folder} Мои чеки",
                        callback_data=f"check_panel_my:{message.from_user.id}",
                    )
                ],
            ]
        ),
        disable_web_page_preview=True,
    )


@app_context.dp.message(
    lambda message: (
        str(getattr(message, "text", "") or "")
        .strip()
        .lower()
        .startswith(("промо ", "/promo "))
    )
)
async def handle_promo(message: Message):
    try:
        parts = str(message.text or "").strip().split(maxsplit=1)
        if len(parts) != 2:
            return await message.reply(
                f"{E.info} <b>Формат активации:</b> <code>промо КОД</code>"
            )

        promo_name = parts[1].strip()
        promo = load_promo(promo_name)
        if not promo:
            return await message.reply(
                f"{E.no} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, такого промокода сейчас нет.</b>"
            )

        user_id = str(message.from_user.id)
        if promo["remaining_activations"] <= 0:
            return await message.reply(
                f"{E.stop} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, этот промокод уже закончился.</b>"
            )
        if user_id in promo["claimed"]:
            return await message.reply(
                f"{E.huh} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ты уже использовал этот промокод.</b>"
            )

        data = await load_data(user_id)
        data["rbits"] = data.get("rbits", 0) + promo["reward"]
        await save_data(user_id, data)

        promo["claimed"] = [*promo["claimed"], user_id]
        promo["remaining_activations"] -= 1
        save_promo(promo["name"], promo)

        await message.reply(
            f"{E.check_mark} <b>Промокод <code>{escape(promo['name'])}</code> принят.</b>\n{gline()}\n"
            f"{E.gift} <b>Начислено:</b> {format_balance(promo['reward'])} rBits\n"
            f"{E.people} <b>Осталось активаций:</b> {promo['remaining_activations']}"
        )
    except Exception as e:
        await handle_error(message.from_user.username, e, message.from_user.id, 106)


@app_context.dp.message(Command("new_promo"))
async def handle_new_promo(message: Message, command: CommandObject):
    if message.from_user.id not in SPECIAL_ADMINS:
        return

    parts = (command.args or "").split()
    if len(parts) != 3:
        return await message.reply(
            f"{E.info} <b>Формат:</b> <code>/new_promo название награда активации</code>"
        )

    name = parts[0].strip()
    reward = parse_bet_input(parts[1])
    try:
        activations = int(parts[2])
    except Exception:
        activations = 0

    if not name or reward <= 0 or activations <= 0:
        return await message.reply(
            f"{E.no} <b>Проверь данные промокода.</b>\n\n<blockquote>Название должно быть непустым, а награда и количество активаций должны быть больше нуля.</blockquote>"
        )

    if load_promo(name):
        return await message.reply(
            f"{E.huh} <b>Промокод с именем <code>{name}</code> уже существует.</b>"
        )

    save_promo(
        name,
        {
            "name": name,
            "reward": reward,
            "claimed": [],
            "remaining_activations": activations,
        },
    )

    await message.reply(
        f"{E.check_mark} <b>Новый промокод сохранён.</b>\n{gline()}\n"
        f"{E.pin} <b>Название:</b> <code>{name}</code>\n"
        f"{E.gift} <b>Награда:</b> {format_balance(reward)} rBits\n"
        f"{E.people} <b>Активаций:</b> {activations}",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{E.link} Отправить в канал",
                        callback_data=f"promo_publish:{name}",
                    )
                ]
            ]
        ),
    )


@app_context.dp.callback_query(F.data.startswith("promo_publish:"))
async def promo_publish_callback(callback: CallbackQuery):
    if callback.from_user.id not in SPECIAL_ADMINS:
        return await callback.answer(
            "\u041d\u0435\u0442 \u0434\u043e\u0441\u0442\u0443\u043f\u0430.",
            show_alert=True,
        )

    promo_name = str(callback.data or "").split(":", 1)[1].strip()
    promo = load_promo(promo_name)
    if not promo:
        return await callback.answer(
            "\u041f\u0440\u043e\u043c\u043e\u043a\u043e\u0434 \u043d\u0435 \u043d\u0430\u0439\u0434\u0435\u043d.",
            show_alert=True,
        )

    promo_name = str(promo.get("name") or promo_name)
    activations = int(promo.get("remaining_activations", 0) or 0)
    try:
        sent_message = await bot.send_message(
            -1003518695926,
            build_promo_channel_text(promo_name, activations),
        )
    except TelegramForbiddenError:
        return await callback.answer(
            "\u0411\u043e\u0442\u0430 \u043d\u0435\u0442 \u0432 \u043a\u0430\u043d\u0430\u043b\u0435 \u0438\u043b\u0438 \u043d\u0435\u0442 \u043f\u0440\u0430\u0432\u0430 \u043d\u0430 \u043e\u0442\u043f\u0440\u0430\u0432\u043a\u0443.",
            show_alert=True,
        )

    await callback.message.edit_reply_markup(
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{E.check_mark} \u0410\u043a\u0442\u0438\u0432\u0438\u0440\u043e\u0432\u0430\u043d\u043e",
                        callback_data=f"promo_close:{promo_name}:{sent_message.message_id}",
                    )
                ]
            ]
        )
    )
    await callback.answer(
        "\u041e\u0442\u043f\u0440\u0430\u0432\u043b\u0435\u043d\u043e \u0432 \u043a\u0430\u043d\u0430\u043b."
    )


@app_context.dp.callback_query(F.data.startswith("promo_close:"))
async def promo_close_callback(callback: CallbackQuery):
    try:
        _, promo_name, channel_message_id = str(callback.data or "").split(":", 2)
    except ValueError:
        return await callback.answer(
            "\u041d\u0435\u043a\u043e\u0440\u0440\u0435\u043a\u0442\u043d\u044b\u0435 \u0434\u0430\u043d\u043d\u044b\u0435.",
            show_alert=True,
        )

    promo = load_promo(promo_name)
    if not promo:
        return await callback.answer(
            "\u041f\u0440\u043e\u043c\u043e\u043a\u043e\u0434 \u043d\u0435 \u043d\u0430\u0439\u0434\u0435\u043d.",
            show_alert=True,
        )

    await bot.edit_message_text(
        build_promo_channel_text(
            str(promo.get("name") or promo_name),
            int(promo.get("remaining_activations", 0) or 0),
            crossed=True,
        ),
        chat_id=-1003518695926,
        message_id=int(channel_message_id),
    )
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer()


@app_context.dp.message(F.text.lower().in_(["/top", "топ", "/top@griskbot"]))
async def top_players(message: Message):
    try:
        await sync_leader_statuses()
        now = time.time()
        if now - TOP_CACHE["time"] < TOP_CACHE_TTL and TOP_CACHE["text"]:
            return await message.answer(TOP_CACHE["text"])

        profiles = load_all_profiles()
        players = []
        for uid, data in profiles:
            balance = float(data.get("rbits", 0) or 0)
            players.append((uid, balance))

        players.sort(key=lambda item: item[1], reverse=True)
        top = players[:10]
        user_rank = next(
            (
                index
                for index, (uid, _) in enumerate(players, 1)
                if uid == str(message.from_user.id)
            ),
            None,
        )

        if not top:
            text = f"{E.trophy} <b>Глобальный топ по rBits пока пуст.</b>"
        else:
            lines = [
                f"{E.trophy} <b>Глобальный топ по rBits</b>",
                gline(),
            ]
            for index, (uid, balance) in enumerate(top, 1):
                try:
                    chat = await bot.get_chat(int(uid))
                    first_name = getattr(chat, "first_name", None) or f"ID {uid}"
                except Exception:
                    first_name = f"ID {uid}"
                lines.append(
                    f"<b>{index}.</b> {await gsname(first_name, int(uid))} — <code>{format_balance(balance)} rBits</code>"
                )
            lines.append(
                f"\n<blockquote>{E.fire} Твое место в общем рейтинге: {user_rank or '—'}</blockquote>"
            )
            text = "\n".join(lines)

        TOP_CACHE["time"] = now
        TOP_CACHE["text"] = text
        await message.answer(text)
    except Exception as e:
        await handle_error(message.from_user.username, e, message.from_user.id, 107)


@app_context.dp.message(
    lambda m: (
        isinstance(getattr(m, "text", None), str)
        and (m.text or "").strip().lower()
        in {
            "топ чат",
            "топ чата",
            "топ ч",
        }
    )
)
async def top_players_chat(message: Message):
    try:
        if message.chat.type == "private":
            return await message.answer(
                f"{E.info} <b>Рейтинг чата доступен только в группах.</b>"
            )

        chat_id = int(message.chat.id)
        now = time.time()
        cached = TOP_CHAT_CACHE.get(chat_id)
        if cached and now - cached["time"] < TOP_CHAT_CACHE_TTL and cached.get("text"):
            return await message.answer(cached["text"])

        progress = await message.answer(f"{E.waiting} Собираю топ этого чата...")
        profiles = load_all_profiles()
        players = []

        for uid, data in profiles:
            try:
                member = await bot.get_chat_member(chat_id, int(uid))
            except Exception:
                continue

            status = str(getattr(member, "status", "") or "").lower()
            if status in {"left", "kicked"}:
                continue

            balance = float(data.get("rbits", 0) or 0)
            user_obj = getattr(member, "user", None)
            first_name = getattr(user_obj, "first_name", None) or f"ID {uid}"
            players.append((str(uid), balance, first_name))
            if len(players) >= TOP_CHAT_SCAN_LIMIT:
                break

        players.sort(key=lambda item: item[1], reverse=True)
        top = players[:10]
        user_rank = next(
            (
                index
                for index, (uid, _, _) in enumerate(players, 1)
                if uid == str(message.from_user.id)
            ),
            None,
        )

        if not top:
            text = f"{E.trophy} <b>В этом чате пока нет участников для рейтинга.</b>"
        else:
            chat_title = getattr(message.chat, "title", None) or "Этот чат"
            lines = [
                f"{E.trophy} <b>Топ чата по rBits</b>: {html.quote(chat_title)}",
                gline(),
            ]
            for index, (uid, balance, first_name) in enumerate(top, 1):
                lines.append(
                    f"<b>{index}.</b> {await gsname(first_name, int(uid))} — <code>{format_balance(balance)} rBits</code>"
                )
            lines.append(
                f"\n<blockquote>{E.fire} \u0422\u0432\u043e\u0435 \u043c\u0435\u0441\u0442\u043e \u0432 \u044d\u0442\u043e\u043c \u0447\u0430\u0442\u0435: {user_rank or '\u2014'}</blockquote>"
            )
            text = "\n".join(lines)

        TOP_CHAT_CACHE[chat_id] = {"time": now, "text": text}
        await progress.edit_text(text)
    except Exception as e:
        await handle_error(message.from_user.username, e, message.from_user.id, 108)


def build_admin_commands_text() -> str:
    return (
        f"{E.settings} <b>Админ-команды</b>\n{gline()}\n"
        f"<code>/admin</code> - панель\n"
        f"<code>/get &lt;id&gt;</code> - карточка игрока\n"
        f"<code>выдать &lt;сумма&gt; &lt;id&gt;</code> - выдать rBits по ID или ответом\n"
        f"<code>выдать_потс &lt;сумма&gt; &lt;id&gt;</code> - выдать xPots по ID или ответом\n"
        f"<code>/ban &lt;id&gt; [1h|1d|perm] [причина]</code>\n"
        f"<code>/unban &lt;id&gt;</code>\n"
        f"<code>/add_admin &lt;id&gt; perms=panel,get,grant_rbits rbits_limit=50к xpots_limit=100</code>\n"
        f"<code>/remove_admin &lt;id&gt;</code>\n"
        f"<code>/gdata</code> - резервная копия\n"
        f"<code>/restore</code> - восстановление из ZIP\n"
        f"<blockquote>{E.info} Для выдачи через панель сначала открой игрока командой <code>/get id</code>.</blockquote>"
    )


@app_context.dp.message(Command("admin"))
async def admin_panel_command(message: Message):
    if not await has_admin_permission(message.from_user.id, "panel"):
        return
    await message.answer(
        f"{E.settings} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ты в админ-панели.</b>\n{gline()}\n"
        f"{E.pin} Выбирай действие ниже.",
        reply_markup=build_admin_panel_markup(message.from_user.id),
    )


@app_context.dp.callback_query(F.data.startswith("admin_action:"))
async def admin_action_callback(callback: CallbackQuery):
    try:
        _, owner_raw, action = callback.data.split(":")
        owner_id = int(owner_raw)
    except Exception:
        return await callback.answer("Некорректное действие.", show_alert=True)
    if callback.from_user.id != owner_id:
        return await callback.answer("Это не твоя панель.", show_alert=True)
    if not await has_admin_permission(callback.from_user.id, "panel"):
        return await callback.answer("Нет доступа.", show_alert=True)

    if action == "commands":
        await callback.message.edit_text(
            build_admin_commands_text(),
            reply_markup=build_admin_panel_markup(callback.from_user.id),
        )
        return await callback.answer()

    if action == "admins":
        rows = await load_admin_rows()
        lines = [f"{E.people} <b>Список админов</b>", gline()]
        if not rows:
            lines.append("Админы из БД пока не добавлены.")
        else:
            for row in rows[:20]:
                lines.append(
                    f"<b>{row['user_id']}</b>\n"
                    f"{E.todo} Права: {format_admin_permissions(row['permissions'])}\n"
                    f"{E.money} Лимиты: {format_admin_limits(row['limits'])}"
                )
        await callback.message.edit_text(
            "\n".join(lines),
            reply_markup=build_admin_panel_markup(callback.from_user.id),
        )
        return await callback.answer()

    if action == "logs":
        append_app_log(
            kind="admin",
            user_id=callback.from_user.id,
            username=callback.from_user.username,
            text="Открыл раздел логов",
        )
        entries = load_app_logs("all")
        text, total_pages = render_logs_page(entries, "all", 0)
        await callback.message.edit_text(
            text,
            reply_markup=build_logs_keyboard(
                callback.from_user.id, "all", 0, total_pages
            ),
        )
        return await callback.answer()

    if action in {"grant_rbits", "grant_xpots"}:
        permission = action
        if not await has_admin_permission(callback.from_user.id, permission):
            return await callback.answer("Нет доступа.", show_alert=True)
        append_app_log(
            kind="admin",
            user_id=callback.from_user.id,
            username=callback.from_user.username,
            text=f"Начал выдачу {'rBits' if action == 'grant_rbits' else 'xPots'}",
        )
        ADMIN_PENDING_ACTIONS[int(callback.from_user.id)] = {
            "action": action,
            "step": "amount",
        }
        label = "rBits" if action == "grant_rbits" else "xPots"
        await callback.message.answer(
            f"{E.pencil} <b>Выдача {label}</b>\n{gline()}\n"
            f"Сначала отправь сумму одним сообщением.\n"
            f"<blockquote>{E.info} Для отмены отправь <code>отмена</code>.</blockquote>"
        )
        return await callback.answer()

    if action == "home":
        await callback.message.edit_text(
            f"{E.settings} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, ты в админ-панели.</b>\n{gline()}\n"
            f"{E.pin} Выбирай действие ниже.",
            reply_markup=build_admin_panel_markup(callback.from_user.id),
        )
        return await callback.answer()

    return await callback.answer("Открой игрока через /get id.", show_alert=True)


@app_context.dp.callback_query(F.data.startswith("admin_logs:"))
async def admin_logs_callback(callback: CallbackQuery):
    try:
        _, owner_raw, kind_filter, page_raw = str(callback.data or "").split(":", 3)
        owner_id = int(owner_raw)
        page = int(page_raw)
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)

    if callback.from_user.id != owner_id:
        return await callback.answer("Это не твоя панель.", show_alert=True)
    if not await has_admin_permission(callback.from_user.id, "panel"):
        return await callback.answer("Нет доступа.", show_alert=True)
    if kind_filter == "noop":
        return await callback.answer()

    entries = load_app_logs(kind_filter)
    text, total_pages = render_logs_page(entries, kind_filter, page)
    await callback.message.edit_text(
        text,
        reply_markup=build_logs_keyboard(owner_id, kind_filter, page, total_pages),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("admin_logs_clear:"))
async def admin_logs_clear_callback(callback: CallbackQuery):
    try:
        _, owner_raw, kind_filter, page_raw = str(callback.data or "").split(":", 3)
        owner_id = int(owner_raw)
        page = int(page_raw)
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)

    if callback.from_user.id != owner_id:
        return await callback.answer("Это не твоя панель.", show_alert=True)
    if callback.from_user.id != app_context.THE_OWNER:
        return await callback.answer("Нет доступа.", show_alert=True)

    markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Да, очистить",
                    callback_data=f"admin_logs_clear_confirm:{owner_id}:{kind_filter}:{page}",
                ),
                InlineKeyboardButton(
                    text="Отмена",
                    callback_data=f"admin_logs:{owner_id}:{kind_filter}:{page}",
                ),
            ]
        ]
    )
    await callback.message.edit_text(
        f"{E.stop} <b>Очистить файл логов?</b>\n{gline()}\n"
        f"<blockquote>Это действие удалит все сохранённые логи без возможности восстановления.</blockquote>",
        reply_markup=markup,
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("admin_logs_clear_confirm:"))
async def admin_logs_clear_confirm_callback(callback: CallbackQuery):
    try:
        _, owner_raw, kind_filter, page_raw = str(callback.data or "").split(":", 3)
        owner_id = int(owner_raw)
        page = int(page_raw)
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)

    if callback.from_user.id != owner_id:
        return await callback.answer("Это не твоя панель.", show_alert=True)
    if callback.from_user.id != app_context.THE_OWNER:
        return await callback.answer("Нет доступа.", show_alert=True)

    clear_app_logs()
    append_app_log(
        kind="admin",
        user_id=callback.from_user.id,
        username=callback.from_user.username,
        text="Очистил файл логов",
    )
    entries = load_app_logs(kind_filter)
    text, total_pages = render_logs_page(entries, kind_filter, 0)
    await callback.message.edit_text(
        text,
        reply_markup=build_logs_keyboard(owner_id, kind_filter, 0, total_pages),
    )
    await callback.answer("Логи очищены.")


@app_context.dp.message(Command("add_admin"))
async def add_admin_command(message: Message):
    if message.from_user.id not in SPECIAL_ADMINS:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 2:
        return await message.answer(
            f"{E.info} <b>Использование:</b> <code>/add_admin id</code>"
        )
    try:
        target_id = int(parts[1])
    except Exception:
        return await message.answer(f"{E.no} <b>Неверный ID.</b>")

    existing = await get_admin_record(target_id)
    permissions = dict(ADMIN_DEFAULT_PERMISSIONS)
    limits = {"grant_rbits": None, "grant_xpots": None}
    if existing:
        permissions.update(existing.get("permissions") or {})
        limits.update(existing.get("limits") or {})

    ADMIN_SETUP_SESSIONS[int(message.from_user.id)] = {
        "target_id": target_id,
        "permissions": permissions,
        "limits": limits,
    }
    await message.answer(
        build_admin_setup_text(target_id, permissions, limits),
        reply_markup=build_admin_setup_markup(
            message.from_user.id, target_id, permissions, limits
        ),
    )


@app_context.dp.message(Command("remove_admin"))
async def remove_admin_command(message: Message):
    if message.from_user.id not in SPECIAL_ADMINS:
        return
    parts = (message.text or "").strip().split()
    if len(parts) != 2:
        return await message.answer(
            f"{E.info} <b>Использование:</b> <code>/remove_admin id</code>"
        )
    try:
        target_id = int(parts[1])
    except Exception:
        return await message.answer(f"{E.no} <b>Неверный ID.</b>")
    await delete_admin_record(target_id)
    await message.answer(
        f"{E.check_mark} <b>Администратор удалён:</b> <code>{target_id}</code>"
    )


@app_context.dp.callback_query(F.data.startswith("admin_setup:"))
async def admin_setup_callback(callback: CallbackQuery):
    try:
        _, owner_raw, action, target_raw, payload = callback.data.split(":")
        owner_id = int(owner_raw)
        target_id = int(target_raw)
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)

    if callback.from_user.id != owner_id:
        return await callback.answer("Это не твоя настройка.", show_alert=True)
    if callback.from_user.id not in SPECIAL_ADMINS:
        return await callback.answer("Нет доступа.", show_alert=True)

    session = ADMIN_SETUP_SESSIONS.get(owner_id)
    if not session or int(session.get("target_id", 0)) != target_id:
        return await callback.answer("Сессия настройки устарела.", show_alert=True)

    permissions = dict(session.get("permissions") or {})
    limits = dict(session.get("limits") or {})

    if action == "toggle":
        permissions[payload] = not bool(permissions.get(payload, False))
    elif action == "limit":
        presets = ADMIN_LIMIT_PRESETS.get(payload, [None])
        current = limits.get(payload)
        try:
            next_index = (presets.index(current) + 1) % len(presets)
        except ValueError:
            next_index = 0
        limits[payload] = presets[next_index]
    elif action == "save":
        async with ADMIN_DB_LOCK:
            await save_admin_record(target_id, permissions, limits)
        ADMIN_SETUP_SESSIONS.pop(owner_id, None)
        await callback.message.edit_text(
            f"{E.check_mark} <b>Администратор сохранён.</b>\n{gline()}\n"
            f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
            f"{E.todo} <b>Права:</b> {format_admin_permissions(permissions)}\n"
            f"{E.money} <b>Лимиты:</b> {format_admin_limits(limits)}"
        )
        return await callback.answer()
    elif action == "cancel":
        ADMIN_SETUP_SESSIONS.pop(owner_id, None)
        await callback.message.edit_text(
            f"{E.no} <b>Настройка администратора отменена.</b>"
        )
        return await callback.answer()
    else:
        return await callback.answer("Неизвестное действие.", show_alert=True)

    session["permissions"] = permissions
    session["limits"] = limits
    ADMIN_SETUP_SESSIONS[owner_id] = session
    await callback.message.edit_text(
        build_admin_setup_text(target_id, permissions, limits),
        reply_markup=build_admin_setup_markup(owner_id, target_id, permissions, limits),
    )
    await callback.answer()


@app_context.dp.message(F.text.startswith("/get"))
async def admin_get_command(message: Message):
    if not await has_admin_permission(message.from_user.id, "get"):
        return
    parts = (message.text or "").strip().split()
    target_id = None
    if len(parts) >= 2:
        try:
            target_id = int(parts[1])
        except Exception:
            return await message.answer(f"{E.no} <b>Неверный ID.</b>")
    elif message.reply_to_message and message.reply_to_message.from_user:
        target_id = int(message.reply_to_message.from_user.id)
    else:
        return await message.answer(
            f"{E.info} <b>Использование:</b> <code>/get id</code> или ответом на сообщение."
        )

    data = await load_data(str(target_id))
    if not data:
        return await message.answer(f"{E.no} <b>Игрок не найден.</b>")

    ban_status = "нет"
    row = get_ban_row(target_id)
    if row:
        ban_status = f"{format_remaining(int(row['created_at'] or 0), row['duration'])}; причина: {row['reason'] or 'не указана'}"

    total_donated = Decimal(str(data.get("total_donated", 0) or 0))
    crashed_user = False
    try:
        chat = await bot.get_chat(target_id)
        first_name = (
            getattr(chat, "first_name", None)
            or getattr(chat, "title", None)
            or str(target_id)
        )
    except Exception:
        crashed_user = True
        first_name = str(target_id)

    await message.answer(
        f"{E.pin} <b>Карточка игрока</b>\n{gline()}\n"
        f"{E.person} <b>Игрок:</b> {await gsname(first_name, target_id)}\n"
        f"{E.link} <b>ID:</b> <code>{target_id}</code>\n"
        f"{E.key} <b>Статус:</b> {get_status_title(int(data.get('status', 0) or 0))}\n"
        f"{E.money} <b>rBits:</b> {format_balance(data.get('rbits', 0))}\n"
        f"{E.diamond} <b>xPots:</b> {format_balance(data.get('xpots', 0))}\n"
        f"{E.fire} <b>Выиграно:</b> {format_balance(data.get('won_coins', 0))}\n"
        f"{E.pensive} <b>Проиграно:</b> {format_balance(data.get('lost_coins', 0))}\n"
        f"{E.bags} <b>Донат:</b> ${format_usd_amount(total_donated)}\n"
        f"{E.stop} <b>Бан:</b> {ban_status}",
        reply_markup=build_admin_target_markup(
            message.from_user.id, target_id, crashed_user
        ),
    )


def resolve_admin_target_id(
    message: Message, parts: list[str], index: int = 2
) -> int | None:
    if len(parts) >= index + 1:
        try:
            return int(parts[index])
        except Exception:
            return None
    if message.reply_to_message and message.reply_to_message.from_user:
        return int(message.reply_to_message.from_user.id)
    return None


def reset_player_data(data: dict[str, Any]) -> dict[str, Any]:
    cleaned = dict(data or {})
    for key in (
        "rbits",
        "xpots",
        "lost_coins",
        "won_coins",
        "status",
        "referrals",
        "refferals",
        "played_games",
    ):
        cleaned[key] = 0
    return cleaned


@app_context.dp.message(F.text.lower().startswith("выдать_потс"))
async def admin_give_xpots_command(message: Message):
    if not await has_admin_permission(message.from_user.id, "grant_xpots"):
        return

    parts = (message.text or "").strip().split()
    if len(parts) < 2:
        return await message.answer(
            f"{E.info} <b>Использование:</b> <code>выдать_потс сумма id</code> или ответом на сообщение <code>выдать_потс сумма</code>"
        )

    amount = parse_bet_input(parts[1])
    if amount <= 0:
        return await message.answer(f"{E.no} <b>Укажи корректную сумму.</b>")

    limit = await admin_limit_for(message.from_user.id, "grant_xpots")
    if limit is not None and amount > limit:
        return await message.answer(
            f"{E.stop} <b>Превышен лимит.</b>\n\n<blockquote>Максимум: {format_balance(limit)}</blockquote>"
        )

    target_id = None
    if len(parts) >= 3:
        try:
            target_id = int(parts[2])
        except Exception:
            return await message.answer(f"{E.no} <b>Неверный ID.</b>")
    elif message.reply_to_message and message.reply_to_message.from_user:
        target_id = int(message.reply_to_message.from_user.id)
    else:
        return await message.answer(
            f"{E.info} <b>Укажи ID третьим аргументом или используй команду ответом на сообщение.</b>"
        )

    data = await load_data(str(target_id))
    data["xpots"] = int(data.get("xpots", 0) or 0) + int(amount)
    await save_data(str(target_id), data)
    await consume_admin_limit(message.from_user.id, "grant_xpots", int(amount))
    append_app_log(
        kind="accrual",
        user_id=message.from_user.id,
        username=message.from_user.username,
        text=f"Выдал xPots: target={target_id} amount={int(amount)}",
    )
    await notify_user_event(
        target_id,
        f"{E.check_mark} <b>Тебе начислены xPots.</b>\n{gline()}\n"
        f"{E.diamond} <b>Сумма:</b> {format_balance(amount)} xPots",
    )
    await message.answer(
        f"{E.check_mark} <b>Начисление выполнено.</b>\n{gline()}\n"
        f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
        f"{E.diamond} <b>Выдано:</b> {format_balance(amount)} xPots"
    )


@app_context.dp.message(F.text.lower().startswith("выдать"))
async def admin_give_command(message: Message):
    if not await has_admin_permission(message.from_user.id, "grant_rbits"):
        return

    parts = (message.text or "").strip().split()
    if len(parts) < 2:
        return await message.answer(
            f"{E.info} <b>Использование:</b> <code>выдать сумма id</code> или ответом на сообщение <code>выдать сумма</code>"
        )

    amount = parse_bet_input(parts[1])
    if amount <= 0:
        return await message.answer(f"{E.no} <b>Укажи корректную сумму.</b>")

    limit = await admin_limit_for(message.from_user.id, "grant_rbits")
    if limit is not None and amount > limit:
        return await message.answer(
            f"{E.stop} <b>Превышен лимит.</b>\n\n<blockquote>Максимум: {format_balance(limit)}</blockquote>"
        )

    target_id = None
    if len(parts) >= 3:
        try:
            target_id = int(parts[2])
        except Exception:
            return await message.answer(f"{E.no} <b>Неверный ID.</b>")
    elif message.reply_to_message and message.reply_to_message.from_user:
        target_id = int(message.reply_to_message.from_user.id)
    else:
        return await message.answer(
            f"{E.info} <b>Укажи ID третьим аргументом или используй команду ответом на сообщение.</b>"
        )

    data = await load_data(str(target_id))
    data["rbits"] = int(data.get("rbits", 0) or 0) + int(amount)
    await save_data(str(target_id), data)
    await consume_admin_limit(message.from_user.id, "grant_rbits", int(amount))
    append_app_log(
        kind="accrual",
        user_id=message.from_user.id,
        username=message.from_user.username,
        text=f"Выдал rBits: target={target_id} amount={int(amount)}",
    )
    await notify_user_event(
        target_id,
        f"{E.check_mark} <b>Тебе начислены rBits.</b>\n{gline()}\n"
        f"{E.money} <b>Сумма:</b> {format_balance(amount)} rBits",
    )
    await message.answer(
        f"{E.check_mark} <b>Начисление выполнено.</b>\n{gline()}\n"
        f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
        f"{E.money} <b>Выдано:</b> {format_balance(amount)} rBits"
    )


@app_context.dp.message(Command("zero_balance"))
@app_context.dp.message(
    F.text.func(
        lambda text: (
            bool(text) and text.split()[0].lower() in {"обнулить", "обнулить_баланс"}
        )
    )
)
async def admin_zero_balance_command(message: Message):
    if message.from_user.id not in SPECIAL_ADMINS:
        return

    parts = (message.text or "").strip().split()
    target_id = resolve_admin_target_id(message, parts)
    if target_id is None:
        return await message.answer(
            f"{E.info} <b>Использование:</b> <code>обнулить id</code> или ответом на сообщение <code>обнулить</code>"
        )

    data = await load_existing_data(str(target_id))
    if not data:
        return await message.answer(f"{E.no} <b>Игрок не зарегистрирован.</b>")

    old_balance = int(data.get("rbits", 0) or 0)
    data["rbits"] = 0
    await save_data(str(target_id), data)
    append_app_log(
        kind="admin",
        user_id=message.from_user.id,
        username=message.from_user.username,
        text=f"Обнулил rBits: target={target_id} old={old_balance}",
    )
    await notify_user_event(
        target_id,
        f"{E.stop} <b>Твой баланс rBits обнулён администратором.</b>",
    )
    await message.answer(
        f"{E.check_mark} <b>Баланс обнулён.</b>\n{gline()}\n"
        f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
        f"{E.money} <b>Было:</b> {format_balance(old_balance)} rBits\n"
        f"{E.money} <b>Стало:</b> 0 rBits"
    )


@app_context.dp.message(Command("zero_xpots"))
@app_context.dp.message(
    F.text.func(lambda text: bool(text) and text.split()[0].lower() == "обнулить_потс")
)
async def admin_zero_xpots_command(message: Message):
    if message.from_user.id not in SPECIAL_ADMINS:
        return

    parts = (message.text or "").strip().split()
    target_id = resolve_admin_target_id(message, parts)
    if target_id is None:
        return await message.answer(
            f"{E.info} <b>Использование:</b> <code>обнулить_потс id</code> или ответом на сообщение <code>обнулить_потс</code>"
        )

    data = await load_existing_data(str(target_id))
    if not data:
        return await message.answer(f"{E.no} <b>Игрок не зарегистрирован.</b>")

    old_balance = int(data.get("xpots", 0) or 0)
    data["xpots"] = 0
    await save_data(str(target_id), data)
    append_app_log(
        kind="admin",
        user_id=message.from_user.id,
        username=message.from_user.username,
        text=f"Обнулил xPots: target={target_id} old={old_balance}",
    )
    await notify_user_event(
        target_id,
        f"{E.stop} <b>Твой баланс xPots обнулён администратором.</b>",
    )
    await message.answer(
        f"{E.check_mark} <b>xPots обнулены.</b>\n{gline()}\n"
        f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
        f"{E.diamond} <b>Было:</b> {format_balance(old_balance)} xPots\n"
        f"{E.diamond} <b>Стало:</b> 0 xPots"
    )


@app_context.dp.message(Command("zero_all"))
@app_context.dp.message(
    F.text.func(
        lambda text: (
            bool(text) and text.split()[0].lower() in {"обнулить_всё", "обнулить_все"}
        )
    )
)
async def admin_zero_all_command(message: Message):
    if message.from_user.id not in SPECIAL_ADMINS:
        return

    parts = (message.text or "").strip().split()
    target_id = resolve_admin_target_id(message, parts)
    if target_id is None:
        return await message.answer(
            f"{E.info} <b>Использование:</b> <code>обнулить_всё id</code> или ответом на сообщение <code>обнулить_всё</code>"
        )

    data = await load_existing_data(str(target_id))
    if not data:
        return await message.answer(f"{E.no} <b>Игрок не зарегистрирован.</b>")

    old_rbits = int(data.get("rbits", 0) or 0)
    old_xpots = int(data.get("xpots", 0) or 0)
    old_won = int(data.get("won_coins", 0) or 0)
    old_lost = int(data.get("lost_coins", 0) or 0)
    old_games = int(data.get("played_games", 0) or 0)
    old_status = int(data.get("status", 0) or 0)
    data = reset_player_data(data)
    await save_data(str(target_id), data)
    append_app_log(
        kind="admin",
        user_id=message.from_user.id,
        username=message.from_user.username,
        text=(
            f"Обнулил игрока: target={target_id} "
            f"rbits={old_rbits} xpots={old_xpots} won={old_won} lost={old_lost} "
            f"games={old_games} status={old_status}"
        ),
    )
    await notify_user_event(
        target_id,
        f"{E.stop} <b>Твои основные данные были обнулены администратором.</b>",
    )
    await message.answer(
        f"{E.check_mark} <b>Данные игрока обнулены.</b>\n{gline()}\n"
        f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
        f"{E.money} <b>rBits:</b> {format_balance(old_rbits)} -> 0\n"
        f"{E.diamond} <b>xPots:</b> {format_balance(old_xpots)} -> 0\n"
        f"{E.fire} <b>Выиграно:</b> {format_balance(old_won)} -> 0\n"
        f"{E.pensive} <b>Проиграно:</b> {format_balance(old_lost)} -> 0\n"
        f"{E.todo} <b>Игр:</b> {format_balance(old_games)} -> 0\n"
        f"{E.key} <b>Статус:</b> {old_status} -> 0"
    )


@app_context.dp.message(Command("ban"))
async def admin_ban_command(message: Message):
    if not await has_admin_permission(message.from_user.id, "ban"):
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 2:
        return await message.answer(
            f"{E.info} <b>Использование:</b> <code>/ban id [1h|1d|perm] [причина]</code>"
        )
    try:
        target_id = int(parts[1])
    except Exception:
        return await message.answer(f"{E.no} <b>Неверный ID.</b>")
    if target_id in SPECIAL_ADMINS:
        return await message.answer(f"{E.stop} <b>Нельзя банить SPECIAL_ADMINS.</b>")
    duration = parse_duration(parts[2]) if len(parts) >= 3 else None
    reason_start = 3 if len(parts) >= 3 and parse_duration(parts[2]) is not None else 2
    if len(parts) >= 3 and str(parts[2]).lower() in {
        "perm",
        "forever",
        "permanent",
        "0",
        "навсегда",
    }:
        reason_start = 3
    reason = " ".join(parts[reason_start:]).strip()
    ban_user(target_id, duration, reason)
    await message.answer(
        f"{E.check_mark} <b>Пользователь забанен.</b>\n{gline()}\n"
        f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
        f"{E.calendar} <b>Срок:</b> {format_remaining(int(time.time()), duration)}\n"
        f"{E.pencil} <b>Причина:</b> {reason or 'не указана'}"
    )


@app_context.dp.message(Command("unban"))
async def admin_unban_command(message: Message):
    if not await has_admin_permission(message.from_user.id, "unban"):
        return
    parts = (message.text or "").strip().split()
    if len(parts) != 2:
        return await message.answer(
            f"{E.info} <b>Использование:</b> <code>/unban id</code>"
        )
    try:
        target_id = int(parts[1])
    except Exception:
        return await message.answer(f"{E.no} <b>Неверный ID.</b>")
    if not get_ban_row(target_id):
        return await message.answer(f"{E.info} <b>Пользователь не забанен.</b>")
    unban_user(target_id)
    await message.answer(
        f"{E.check_mark} <b>Пользователь разбанен:</b> <code>{target_id}</code>"
    )


@app_context.dp.callback_query(F.data.startswith("admin_target:"))
async def admin_target_callback(callback: CallbackQuery):
    try:
        _, owner_raw, action, target_raw = callback.data.split(":")
        owner_id = int(owner_raw)
        target_id = int(target_raw)
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)
    if callback.from_user.id != owner_id:
        return await callback.answer("Это не твоя кнопка.", show_alert=True)

    perm_map = {
        "grant_rbits": "grant_rbits",
        "grant_xpots": "grant_xpots",
        "ban": "ban",
        "unban": "unban",
    }
    if action == "grant_status":
        if callback.from_user.id not in SPECIAL_ADMINS:
            return await callback.answer("Нет доступа.", show_alert=True)
        data = await load_data(str(target_id))
        status_id = int(data.get("status", 0) or 0)
        status_title = get_status_title(status_id)
        await callback.message.answer(
            f"{E.lightning} <b>Выдача статуса</b>\n{gline()}\n"
            f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
            f"{E.key} <b>Текущий статус:</b> {status_title}\n\n"
            f"{E.info} Выбери статус ниже.",
            reply_markup=build_admin_status_markup(owner_id, target_id),
        )
        return await callback.answer()
    permission = perm_map.get(action)
    if not permission or not await has_admin_permission(
        callback.from_user.id, permission
    ):
        return await callback.answer("Нет доступа.", show_alert=True)

    if action == "unban":
        if not get_ban_row(target_id):
            return await callback.answer("Пользователь не забанен.", show_alert=True)
        unban_user(target_id)
        await callback.message.answer(
            f"{E.check_mark} <b>Пользователь разбанен:</b> <code>{target_id}</code>"
        )
        return await callback.answer()

    ADMIN_PENDING_ACTIONS[int(callback.from_user.id)] = {
        "action": action,
        "target_id": target_id,
    }
    hints = {
        "grant_rbits": "Отправь сумму rBits одним сообщением.",
        "grant_xpots": "Отправь количество xPots одним сообщением.",
        "ban": "Отправь: <code>1d причина</code> или <code>perm причина</code>.",
    }
    await callback.message.answer(
        f"{E.pencil} <b>Цель:</b> <code>{target_id}</code>\n{gline()}\n"
        f"{hints[action]}\n"
        f"<blockquote>{E.info} Для отмены отправь слово <code>отмена</code>.</blockquote>"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("admin_status:"))
async def admin_status_callback(callback: CallbackQuery):
    try:
        _, owner_raw, target_raw, status_raw = callback.data.split(":")
        owner_id = int(owner_raw)
        target_id = int(target_raw)
        status_id = int(status_raw)
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)
    if callback.from_user.id != owner_id:
        return await callback.answer("Это не твоя кнопка.", show_alert=True)
    if callback.from_user.id not in SPECIAL_ADMINS:
        return await callback.answer("Нет доступа.", show_alert=True)
    if status_id < 0 or status_id >= len(STATUSES):
        return await callback.answer("Неизвестный статус.", show_alert=True)

    data = await load_data(str(target_id))
    data["status"] = status_id
    await save_data(str(target_id), data)
    await notify_user_event(
        target_id,
        f"{E.key} <b>Тебе выдан статус.</b>\n{gline()}\n"
        f"{E.lightning} <b>Новый статус:</b> {get_status_title(status_id)}",
    )

    await callback.message.answer(
        f"{E.check_mark} <b>Статус обновлён.</b>\n{gline()}\n"
        f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
        f"{E.key} <b>Новый статус:</b> {get_status_title(status_id)}"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("admin_back:"))
async def admin_back_callback(callback: CallbackQuery):
    try:
        _, owner_raw, target_raw = callback.data.split(":")
        owner_id = int(owner_raw)
        target_id = int(target_raw)
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)
    if callback.from_user.id != owner_id:
        return await callback.answer("Это не твоя кнопка.", show_alert=True)
    if not await has_admin_permission(callback.from_user.id, "get"):
        return await callback.answer("Нет доступа.", show_alert=True)

    await callback.message.answer(
        f"{E.info} <b>Возврат к действиям по игроку.</b>\n"
        f"<blockquote>ID: <code>{target_id}</code></blockquote>",
        reply_markup=build_admin_target_markup(owner_id, target_id),
    )
    await callback.answer()


@app_context.dp.message(lambda m: int(m.from_user.id) in ADMIN_PENDING_ACTIONS)
async def admin_pending_message(message: Message):
    pending = ADMIN_PENDING_ACTIONS.get(int(message.from_user.id))
    if not pending:
        return
    text = str(message.text or "").strip()
    if text.lower() == "отмена":
        ADMIN_PENDING_ACTIONS.pop(int(message.from_user.id), None)
        return await message.answer(f"{E.no} <b>Действие отменено.</b>")

    action = str(pending["action"])
    step = str(pending.get("step") or "")

    if action in {"grant_rbits", "grant_xpots"} and step == "amount":
        amount = parse_bet_input(text)
        if amount <= 0:
            return await message.answer(f"{E.no} <b>Укажи корректную сумму.</b>")
        limit = await admin_limit_for(message.from_user.id, action)
        if limit is not None and amount > limit:
            return await message.answer(
                f"{E.stop} <b>Превышен лимит.</b>\n\n<blockquote>Максимум: {format_balance(limit)}</blockquote>"
            )
        pending["amount"] = int(amount)
        pending["step"] = "target_id"
        ADMIN_PENDING_ACTIONS[int(message.from_user.id)] = pending
        return await message.answer(
            f"{E.person} <b>Теперь отправь ID пользователя.</b>\n"
            f"<blockquote>{E.money if action == 'grant_rbits' else E.diamond} Сумма: {format_balance(amount)} {'rBits' if action == 'grant_rbits' else 'xPots'}</blockquote>"
        )

    if action in {"grant_rbits", "grant_xpots"} and step == "target_id":
        try:
            target_id = int(text)
        except Exception:
            return await message.answer(f"{E.no} <b>Укажи корректный ID.</b>")
        amount = int(pending.get("amount", 0) or 0)
        data = await load_data(str(target_id))
        field = "rbits" if action == "grant_rbits" else "xpots"
        data[field] = int(data.get(field, 0) or 0) + amount
        await save_data(str(target_id), data)
        await consume_admin_limit(message.from_user.id, action, amount)
        append_app_log(
            kind="accrual",
            user_id=message.from_user.id,
            username=message.from_user.username,
            text=f"Выдал {'rBits' if action == 'grant_rbits' else 'xPots'}: target={target_id} amount={int(amount)}",
        )
        await notify_user_event(
            target_id,
            f"{E.check_mark} <b>Тебе начислены {('rBits' if action == 'grant_rbits' else 'xPots')}.</b>\n{gline()}\n"
            f"{E.money if action == 'grant_rbits' else E.diamond} <b>Сумма:</b> {format_balance(amount)} {('rBits' if action == 'grant_rbits' else 'xPots')}",
        )
        ADMIN_PENDING_ACTIONS.pop(int(message.from_user.id), None)
        label = "rBits" if action == "grant_rbits" else "xPots"
        return await message.answer(
            f"{E.check_mark} <b>Начисление выполнено.</b>\n{gline()}\n"
            f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
            f"{E.money if action == 'grant_rbits' else E.diamond} <b>Выдано:</b> {format_balance(amount)} {label}"
        )

    target_id = int(pending["target_id"])

    if action in {"grant_rbits", "grant_xpots"}:
        amount = parse_bet_input(text)
        if amount <= 0:
            return await message.answer(f"{E.no} <b>Укажи корректную сумму.</b>")
        limit = await admin_limit_for(message.from_user.id, action)
        if limit is not None and amount > limit:
            return await message.answer(
                f"{E.stop} <b>Превышен лимит.</b>\n\n<blockquote>Максимум: {format_balance(limit)}</blockquote>"
            )
        data = await load_data(str(target_id))
        field = "rbits" if action == "grant_rbits" else "xpots"
        data[field] = int(data.get(field, 0) or 0) + int(amount)
        await save_data(str(target_id), data)
        await consume_admin_limit(message.from_user.id, action, int(amount))
        append_app_log(
            kind="accrual",
            user_id=message.from_user.id,
            username=message.from_user.username,
            text=f"Выдал {'rBits' if action == 'grant_rbits' else 'xPots'}: target={target_id} amount={int(amount)}",
        )
        await notify_user_event(
            target_id,
            f"{E.check_mark} <b>Тебе начислены {('rBits' if action == 'grant_rbits' else 'xPots')}.</b>\n{gline()}\n"
            f"{E.money if action == 'grant_rbits' else E.diamond} <b>Сумма:</b> {format_balance(amount)} {('rBits' if action == 'grant_rbits' else 'xPots')}",
        )
        ADMIN_PENDING_ACTIONS.pop(int(message.from_user.id), None)
        label = "rBits" if action == "grant_rbits" else "xPots"
        return await message.answer(
            f"{E.check_mark} <b>Начисление выполнено.</b>\n{gline()}\n"
            f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
            f"{E.money if action == 'grant_rbits' else E.diamond} <b>Выдано:</b> {format_balance(amount)} {label}"
        )

    if action == "ban":
        parts = text.split()
        duration = parse_duration(parts[0]) if parts else None
        reason_start = (
            1
            if parts
            and (
                duration is not None
                or parts[0].lower() in {"perm", "forever", "permanent", "0", "навсегда"}
            )
            else 0
        )
        reason = " ".join(parts[reason_start:]).strip()
        if target_id in SPECIAL_ADMINS:
            return await message.answer(
                f"{E.stop} <b>Нельзя банить SPECIAL_ADMINS.</b>"
            )
        ban_user(target_id, duration, reason)
        ADMIN_PENDING_ACTIONS.pop(int(message.from_user.id), None)
        return await message.answer(
            f"{E.check_mark} <b>Пользователь забанен.</b>\n{gline()}\n"
            f"{E.person} <b>ID:</b> <code>{target_id}</code>\n"
            f"{E.calendar} <b>Срок:</b> {format_remaining(int(time.time()), duration)}\n"
            f"{E.pencil} <b>Причина:</b> {reason or 'не указана'}"
        )


@app_context.dp.message(Command("gdata"))
async def gdata_command(message: Message):
    if not await has_admin_permission(message.from_user.id, "gdata"):
        return
    with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmp:
        zip_path = tmp.name
    try:
        await asyncio.to_thread(build_gdata_zip, zip_path)
        await message.answer_document(
            FSInputFile(zip_path),
            caption=f"{E.files} <b>Резервная копия проекта готова.</b>",
        )
    finally:
        try:
            Path(zip_path).unlink(missing_ok=True)
        except Exception:
            pass


@app_context.dp.message(Command("restore"))
async def restore_command(message: Message):
    if not await has_admin_permission(message.from_user.id, "restore"):
        return

    document = None
    if message.document:
        document = message.document
    elif message.reply_to_message and message.reply_to_message.document:
        document = message.reply_to_message.document

    if not document:
        return await message.answer(
            f"{E.info} <b>Отправь ZIP-файл с командой <code>/restore</code> или ответь этой командой на архив.</b>"
        )

    if not str(document.file_name or "").lower().endswith(".zip"):
        return await message.answer(f"{E.no} <b>Нужен ZIP-архив.</b>")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmp:
        zip_path = tmp.name
    try:
        file = await bot.get_file(document.file_id)
        await bot.download_file(file.file_path, zip_path)
        restored = await asyncio.to_thread(restore_gdata_zip, zip_path)
        if not restored:
            return await message.answer(
                f"{E.no} <b>В архиве нет подходящих файлов для восстановления.</b>"
            )
        await message.answer(
            f"{E.check_mark} <b>Восстановление завершено.</b>\n{gline()}\n"
            f"{E.folder} <b>Файлов:</b> {len(restored)}\n"
            f"<blockquote>{html.quote(', '.join(restored[:10]))}</blockquote>"
        )
    except zipfile.BadZipFile:
        await message.answer(f"{E.no} <b>Архив повреждён.</b>")
    finally:
        try:
            Path(zip_path).unlink(missing_ok=True)
        except Exception:
            pass


@app_context.dp.message(Command("donate", "donation"))
async def donate_menu_command(message: Message, command: CommandObject):
    if message.chat.type != "private":
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{E.strawberry} Открыть в личке",
                        url=f"https://t.me/{BOT_USERNAME}?start=donate",
                    )
                ]
            ]
        )
        return await message.reply(
            f"{E.heart} {await gsname(message.from_user.first_name, message.from_user.id)}, оформить донат можно только в {html.link('личном чате с ботом', f'https://t.me/{BOT_USERNAME}?start=donate')}.",
            reply_markup=kb,
            disable_web_page_preview=True,
        )

    args = (command.args or "").strip()
    if not args:
        return await show_donate_menu(message)

    amount = parse_bet_input(args)
    if amount <= 0:
        return await message.answer(
            f"{E.no} <b>Укажи корректное количество xPots.</b>\n\n<blockquote>Например: <code>/donate 250</code> или <code>/donate 1к</code>.</blockquote>"
        )

    try:
        await send_donate_invoice(message, amount)
    except Exception:
        return await message.answer(
            f"{E.stop} <b>Не удалось создать счёт в Crypto Pay.</b>\n\n<blockquote>Попробуй позже или сообщи администратору.</blockquote>"
        )
    multiplier = await get_donate_multiplier()
    await message.answer(
        f"{E.bill} <b>Счёт на {format_balance(amount * multiplier)} xPots уже отправлен.</b>"
    )


@app_context.dp.message(Command("donate_multiplayer"))
async def donate_multiplier_command(message: Message, command: CommandObject):
    if message.from_user.id not in SPECIAL_ADMINS:
        return

    raw = str(command.args or "").strip()
    try:
        multiplier = int(raw)
    except Exception:
        multiplier = 0

    if multiplier not in {1, 2, 3, 4}:
        return await message.answer(
            f"{E.info} <b>Использование:</b> <code>/donate_multiplayer 1</code>, <code>/donate_multiplayer 2</code>, <code>/donate_multiplayer 3</code> или <code>/donate_multiplayer 4</code>"
        )

    saved = await set_donate_multiplier(multiplier)
    if saved == 1:
        return await message.answer(
            f"{E.check_mark} <b>Донат-акция отключена.</b>\n\n<blockquote>Теперь донат снова работает без дополнительного множителя.</blockquote>"
        )

    await message.answer(
        f"{E.fire} <b>Донат-акция включена: x{saved}.</b>\n{gline()}\n"
        f"{E.diamond} <b>Эффект:</b> любой донат теперь начисляет xPots с множителем x{saved}\n"
        f"<blockquote>Для отключения используй <code>/donate_multiplayer 1</code>.</blockquote>"
    )


@app_context.dp.message(F.text.lower() == "донат")
async def donate_menu_text(message: Message):
    if message.chat.type != "private":
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{E.strawberry} Открыть в личке",
                        url=f"https://t.me/{BOT_USERNAME}?start=donate",
                    )
                ]
            ]
        )
        return await message.reply(
            f"{E.heart} {await gsname(message.from_user.first_name, message.from_user.id)}, раздел доната работает в {html.link('личке с ботом', f'https://t.me/{BOT_USERNAME}?start=donate')}.",
            reply_markup=kb,
            disable_web_page_preview=True,
        )

    await show_donate_menu(message)


@app_context.dp.callback_query(F.data == "donate_menu")
async def donate_menu_callback(callback: CallbackQuery):
    multiplier = await get_donate_multiplier()
    await callback.message.edit_text(
        build_donate_menu_text(multiplier),
        reply_markup=build_donate_menu_markup(),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data == "donate_buy")
async def donate_buy_callback(callback: CallbackQuery):
    multiplier = await get_donate_multiplier()
    await callback.message.edit_text(
        f"{E.diamond} <b>Выбери пакет xPots</b>\n{gline()}\n"
        f"{E.money} <b>Базовый курс:</b> 1$ = {DONATE_XPOTS_PER_USD} xPots\n"
        f"{build_donate_promo_line(multiplier)}"
        f"<blockquote>{E.info} Можно взять готовый набор ниже или отправить команду <code>/donate количество</code>.</blockquote>",
        reply_markup=build_donate_buy_markup(multiplier),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data == "donate_top")
async def donate_top_callback(callback: CallbackQuery):
    await callback.message.edit_text(
        await get_top_donators(10),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{E.diamond} Купить xPots",
                        callback_data="donate_buy",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="⬅️ Назад",
                        callback_data="donate_menu",
                    )
                ],
            ]
        ),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data == "donate_custom_hint")
async def donate_custom_hint_callback(callback: CallbackQuery):
    multiplier = await get_donate_multiplier()
    await callback.message.edit_text(
        f"{E.pencil} <b>Свой объём доната</b>\n{gline()}\n"
        f"{build_donate_promo_line(multiplier)}"
        f"<blockquote>Отправь команду <code>/donate количество</code>, например <code>/donate 750</code>.</blockquote>\n"
        f"{E.money} Цена считается по курсу: 1$ = {DONATE_XPOTS_PER_USD} xPots.",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{E.right_side} К пакетам",
                        callback_data="donate_buy",
                    )
                ]
            ]
        ),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("donate_buy:"))
async def donate_buy_package_callback(callback: CallbackQuery):
    _, xpots_raw = callback.data.split(":")
    try:
        xpots_amount = int(xpots_raw)
    except Exception:
        return await callback.answer(
            "Не удалось разобрать пакет.",
            show_alert=True,
        )

    try:
        await send_donate_invoice(callback.message, xpots_amount)
    except Exception:
        return await callback.answer(
            "Не удалось создать счёт.",
            show_alert=True,
        )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("donate_check:"))
async def donate_check_callback(callback: CallbackQuery):
    try:
        _, invoice_id_raw, xpots_raw = callback.data.split(":")
        invoice_id = int(invoice_id_raw)
        xpots_amount = int(xpots_raw)
    except Exception:
        return await callback.answer("Не удалось проверить счёт.", show_alert=True)

    try:
        invoice = await get_donate_invoice(invoice_id)
    except Exception:
        return await callback.answer("Crypto Pay временно недоступен.", show_alert=True)

    if not invoice:
        return await callback.answer("Счёт не найден.", show_alert=True)

    payload_data = parse_donate_invoice_payload(str(invoice.get("payload") or ""))
    if not payload_data:
        return await callback.answer(
            "Не удалось прочитать данные счёта.", show_alert=True
        )

    owner_id, base_xpots, multiplier = payload_data
    credited_xpots = int(base_xpots) * int(multiplier)
    if owner_id != int(callback.from_user.id):
        return await callback.answer("Это не твой счёт.", show_alert=True)

    if credited_xpots != xpots_amount:
        return await callback.answer(
            "Счёт больше не совпадает с кнопкой проверки.", show_alert=True
        )

    status = str(invoice.get("status") or "")
    if status != "paid":
        return await callback.answer("Оплата ещё не найдена.", show_alert=True)

    user_id = str(callback.from_user.id)
    data = await load_data(user_id)
    if not data:
        await create_user_data(user_id)
        data = await load_data(user_id)

    paid_invoices = data.get("paid_crypto_invoices", [])
    if not isinstance(paid_invoices, list):
        paid_invoices = []
    if invoice_id in paid_invoices:
        return await callback.answer("Этот счёт уже зачислен.", show_alert=True)

    usd_amount = Decimal(str(invoice.get("amount") or "0"))
    data["xpots"] = int(data.get("xpots", 0) or 0) + credited_xpots
    data["total_donated"] = float(data.get("total_donated", 0) or 0) + float(usd_amount)
    paid_invoices.append(invoice_id)
    data["paid_crypto_invoices"] = paid_invoices[-50:]
    await save_data(user_id, data)

    await callback.message.edit_text(
        f"{E.check_mark} <b>Оплата прошла успешно.</b>\n{gline()}\n"
        f"{E.diamond} <b>Начислено:</b> {format_balance(credited_xpots)} xPots\n"
        f"{build_donate_promo_line(multiplier)}"
        f"{E.money} <b>Оплачено:</b> ${format_usd_amount(usd_amount)}"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("unban_check:"))
async def unban_check_callback(callback: CallbackQuery):
    try:
        invoice_id = int(str(callback.data or "").split(":")[1])
    except Exception:
        return await callback.answer("Не удалось проверить счёт.", show_alert=True)

    try:
        invoice = await get_donate_invoice(invoice_id)
    except Exception:
        return await callback.answer("Crypto Pay временно недоступен.", show_alert=True)

    if not invoice:
        return await callback.answer("Счёт не найден.", show_alert=True)

    owner_id = parse_unban_invoice_payload(str(invoice.get("payload") or ""))
    if owner_id is None:
        return await callback.answer(
            "Не удалось прочитать данные счёта.", show_alert=True
        )
    if owner_id != int(callback.from_user.id):
        return await callback.answer("Это не твой счёт.", show_alert=True)

    status = str(invoice.get("status") or "")
    if status != "paid":
        return await callback.answer("Оплата ещё не найдена.", show_alert=True)
    if not get_ban_row(owner_id):
        return await callback.answer("Бан уже снят.", show_alert=True)

    data = await ensure_user_data_exists(str(owner_id))
    paid_invoices = data.get("paid_unban_invoices", [])
    if not isinstance(paid_invoices, list):
        paid_invoices = []
    if invoice_id in paid_invoices:
        return await callback.answer("Этот счёт уже зачислен.", show_alert=True)

    unban_user(owner_id)
    paid_invoices.append(invoice_id)
    data["paid_unban_invoices"] = paid_invoices[-20:]
    await save_data(str(owner_id), data)

    await callback.message.edit_text(
        f"{E.check_mark} <b>Оплата прошла успешно.</b>\n{gline()}\n"
        f"{E.money} <b>Оплачено:</b> ${format_usd_amount(UNBAN_USD_PRICE)}\n"
        f"{E.opened_folder} <b>Разбан:</b> выполнен"
    )
    await callback.answer("Разбан выполнен.")


@app_context.dp.message(
    F.text.lower().in_(
        [
            "топ донат",
            "/donatetop",
            "/donate_top",
        ]
    )
)
async def donate_top_command(message: Message):
    await message.answer(await get_top_donators(10))


@app_context.dp.callback_query(F.data.startswith("buy_check_unlock:"))
async def buy_check_unlock_callback(callback: CallbackQuery):
    owner_id = callback.data.split(":")[1]
    if str(callback.from_user.id) != owner_id:
        return await callback.answer(
            "Эта кнопка не для тебя.",
            show_alert=True,
        )

    data = await load_data(owner_id)
    if bool(data.get("check_unlocked", False)):
        return await callback.answer(
            "Доступ уже открыт.",
            show_alert=True,
        )
    if data.get("rbits", 0) < CHECK_UNLOCK_PRICE:
        return await callback.answer(
            "Не хватает rBits для покупки.",
            show_alert=True,
        )

    data["rbits"] = data.get("rbits", 0) - CHECK_UNLOCK_PRICE
    data["check_unlocked"] = True
    await save_data(owner_id, data)

    await callback.message.edit_text(
        f"{E.unlocked} <b>Раздел чеков разблокирован.</b>\n\n"
        f"<blockquote>{E.money} Списано: {format_balance(CHECK_UNLOCK_PRICE)} rBits</blockquote>"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("check_help_create:"))
async def check_help_create_callback(callback: CallbackQuery):
    owner_id = callback.data.split(":")[1]
    if str(callback.from_user.id) != owner_id:
        return await callback.answer(
            "Эта кнопка не для тебя.",
            show_alert=True,
        )

    await callback.message.edit_text(
        f"{E.pencil} <b>Создание чека</b>\n{gline()}\n"
        f"<code>/check 1000 5</code>\n\n"
        f"<blockquote>{E.info} Первая цифра — сумма на одного человека, вторая — сколько активаций будет у чека.</blockquote>"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("check_panel_my:"))
async def check_panel_my_callback(callback: CallbackQuery):
    owner_id = callback.data.split(":")[1]
    if str(callback.from_user.id) != owner_id:
        return await callback.answer(
            "Эта кнопка не для тебя.",
            show_alert=True,
        )

    checks = list_checks_by_creator(int(owner_id))
    if not checks:
        await callback.message.edit_text(
            f"{E.opened_folder} <b>У тебя пока нет чеков.</b>"
        )
        return await callback.answer()

    lines = [
        f"{E.bill} <b>Твои чеки</b>",
        gline(),
    ]
    keyboard_rows = []
    for check in checks[:10]:
        used_count = len(check.get("claimed", []))
        lines.append(
            f"<b>{check['code']}</b> • {format_balance(check['per_user'])} rBits • {used_count}/{check['total_count']}"
        )
        keyboard_rows.append(
            [
                InlineKeyboardButton(
                    text=f"{E.bill} {check['code']}",
                    callback_data=f"view_check:{check['code']}:{owner_id}",
                ),
                InlineKeyboardButton(
                    text=f"{E.stop2} Отменить",
                    callback_data=f"delete_check:{check['code']}:{owner_id}",
                ),
            ]
        )

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_rows),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("view_check:"))
async def view_check_callback(callback: CallbackQuery):
    _, code, owner_id = callback.data.split(":")
    if str(callback.from_user.id) != owner_id:
        return await callback.answer(
            "Эта кнопка не для тебя.",
            show_alert=True,
        )

    check = load_check(code)
    if not check:
        return await callback.answer(
            "Чек не найден.",
            show_alert=True,
        )

    await callback.message.edit_text(
        format_check_text(check),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="💰 Получить чек",
                        url=build_check_link(code),
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🗑️ Отменить чек",
                        callback_data=f"delete_check:{code}:{owner_id}",
                    )
                ],
            ]
        ),
        disable_web_page_preview=True,
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("delete_check:"))
async def delete_check_callback(callback: CallbackQuery):
    _, code, owner_id = callback.data.split(":")
    if str(callback.from_user.id) != owner_id:
        return await callback.answer(
            "Эта кнопка не для тебя.",
            show_alert=True,
        )

    check = load_check(code)
    if not check:
        return await callback.answer(
            "Чек уже удален.",
            show_alert=True,
        )
    if str(check.get("creator_id")) != owner_id:
        return await callback.answer(
            "Недостаточно прав.",
            show_alert=True,
        )

    refund = int(check.get("remaining", 0) or 0) * int(check.get("per_user", 0) or 0)
    data = await load_data(owner_id)
    data["rbits"] = data.get("rbits", 0) + refund
    await save_data(owner_id, data)
    delete_check(code)

    await callback.message.edit_text(
        f"{E.no} <b>Чек отменен.</b>\n\n"
        f"<blockquote>{E.money} Возвращено: {format_balance(refund)} rBits</blockquote>"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("claim_check:"))
async def claim_check_callback(callback: CallbackQuery):
    _, code, owner_id = callback.data.split(":")
    if str(callback.from_user.id) != owner_id:
        return await callback.answer(
            "Нужно нажать кнопку со своего сообщения.",
            show_alert=True,
        )

    user_id = str(callback.from_user.id)
    data = await load_data(user_id)
    check = load_check(code)
    if not check:
        return await callback.answer(
            "Чек уже недоступен.",
            show_alert=True,
        )
    if user_id in check.get("claimed", []):
        return await callback.answer(
            "Ты уже забирал этот чек.",
            show_alert=True,
        )
    if int(check.get("remaining", 0) or 0) <= 0:
        return await callback.answer(
            "У чека закончились активации.",
            show_alert=True,
        )

    amount = int(check.get("per_user", 0) or 0)
    data["rbits"] = data.get("rbits", 0) + amount
    check["claimed"] = [*check.get("claimed", []), user_id]
    check["remaining"] = int(check.get("remaining", 0) or 0) - 1
    await save_data(user_id, data)
    save_check(code, check)
    await notify_user_event(
        user_id,
        f"{E.check_mark} <b>Тебе зачислены rBits.</b>\n{gline()}\n"
        f"{E.money} <b>Сумма:</b> {format_balance(amount)} rBits\n"
        f"{E.bill} <b>Источник:</b> чек",
    )

    creator_id = str(check.get("creator_id") or "")
    if creator_id:
        try:
            await bot.send_message(
                creator_id,
                f"{E.check_mark} <b>Один из твоих чеков активирован.</b>\n\n"
                f"<blockquote>{E.money} Получатель забрал {format_balance(amount)} rBits</blockquote>",
            )
        except Exception:
            pass

    await callback.message.edit_text(
        f"{E.moneeeey} <b>{await gsname(callback.from_user.first_name, callback.from_user.id)}, по чеку начислено {format_balance(amount)} rBits.</b>\n{gline()}\n"
        f"{E.people} <b>Осталось активаций:</b> {check['remaining']}"
    )
    await callback.answer(
        "Начисление выполнено.",
        show_alert=True,
    )


@app_context.dp.message(
    F.text.lower().in_(
        [
            "ежедневный",
            "ежедневный бонус",
            "/daily",
            "daily",
            "/daily@griskbot",
        ]
    )
)
async def daily_bonus(message: Message):
    try:
        user_id = str(message.from_user.id)
        data = await load_data(user_id)
        if not data:
            await create_user_data(user_id)
            data = await load_data(user_id)

        now = datetime.now(timezone.utc)
        last_daily = data.get("last_daily_bonus")
        streak = int(data.get("daily_streak", 0) or 0)
        cooldown = timedelta(hours=24)
        required_bio = "🎲 @griskbot — новый топовый игровой бот"

        if last_daily:
            last_time = datetime.fromisoformat(last_daily)
            if now - last_time < cooldown:
                remaining = cooldown - (now - last_time)
                hours = int(remaining.total_seconds() // 3600)
                minutes = int((remaining.total_seconds() % 3600) // 60)
                return await message.answer(
                    f"{E.heart} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ты уже получил ежедневный бонус!</b>\n\n"
                    f"<blockquote>{E.notification} Приходи через {hours}ч. {minutes}м.</blockquote>"
                )
            if now - last_time > timedelta(hours=48):
                streak = 0

        try:
            user_profile = await bot.get_chat(message.from_user.id)
            bio = (user_profile.bio or "").strip()
            if required_bio not in bio:
                return await message.answer(
                    f"{E.info} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, для ежедневного бонуса добавь в био строку {html.code(required_bio)}.</b>\n\n"
                    f"<blockquote>{E.notification} После изменения профиля подожди немного и попробуй снова.</blockquote>"
                )
        except Exception as e:
            return await message.answer(
                f"{E.stop} <b>Не удалось проверить описание профиля.</b>\n\n<blockquote>{escape(str(e))}</blockquote>"
            )

        bonus_min = 500
        bonus_max = 1000
        bonus_base = random.randint(bonus_min, bonus_max)
        streak = min(streak + 1, 7)
        bonus_total = bonus_base * streak

        data["rbits"] = data.get("rbits", 0) + bonus_total
        data["last_daily_bonus"] = now.isoformat()
        data["daily_streak"] = streak
        await save_data(user_id, data)

        await message.answer(
            f"{E.moneeeey} <b>{await gsname(message.from_user.first_name, message.from_user.id)}, ты получил ежедневный бонус {bonus_total} rBits!</b>\n{gline()}\n"
            f"{E.pin} <b>Базовый бонус:</b> от {bonus_min} до {bonus_max} rBits\n"
            f"{E.flying_money} <b>Формула:</b> {bonus_base} × {streak}\n"
            f"<blockquote>{E.fire} Твой страйк: {streak}/7\n{E.notification} Возвращайся завтра за следующим бонусом</blockquote>"
        )
    except Exception as e:
        await handle_error(message.from_user.username, e, message.from_user.id, 105)


@app_context.dp.message(Command("exchange"))
async def exchange_command(message: Message, command: CommandObject):
    if message.chat.type != "private":
        return await show_exchange_private_hint(message)
    user_id = str(message.from_user.id)
    args = str(command.args or "").strip().lower()
    if not args:
        data = await ensure_user_data_exists(user_id)
        return await message.answer(
            build_exchange_menu_text(data),
            reply_markup=build_exchange_menu_markup(),
        )

    parts = args.split()
    if len(parts) != 2 or parts[0] not in {"buy", "sell"}:
        return await message.answer(
            f"{E.info} <b>Формат:</b> <code>/exchange buy 5</code> или <code>/exchange sell 5</code>\n\n"
            f"<blockquote>{E.bar_chart} Посмотреть курс: <code>курс</code>.</blockquote>"
        )

    success, text = await apply_exchange_trade(user_id, parts[0], parts[1])
    await message.answer(text)


@app_context.dp.message(
    F.text.lower().in_(
        [
            "обмен",
            "обменник",
            "/exchange@griskbot",
        ]
    )
)
async def exchange_text(message: Message):
    if message.chat.type != "private":
        return await show_exchange_private_hint(message)
    data = await ensure_user_data_exists(str(message.from_user.id))
    await message.answer(
        build_exchange_menu_text(data),
        reply_markup=build_exchange_menu_markup(),
    )


@app_context.dp.message(
    F.text.lower().in_(
        [
            "курс",
            "/курс",
            "/курс@griskbot",
            "/rate",
            "/rate@griskbot",
        ]
    )
)
async def exchange_rate_message(message: Message):
    if message.chat.type != "private":
        return await show_exchange_private_hint(message)
    await message.answer(build_exchange_rates_text())


@app_context.dp.callback_query(F.data == "exchange_menu")
async def exchange_menu_callback(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        return await callback.answer(
            "Обменник работает только в личке.", show_alert=True
        )
    data = await ensure_user_data_exists(str(callback.from_user.id))
    await callback.message.edit_text(
        build_exchange_menu_text(data),
        reply_markup=build_exchange_menu_markup(),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data == "exchange_rate")
async def exchange_rate_callback(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        return await callback.answer(
            "Обменник работает только в личке.", show_alert=True
        )
    await callback.message.edit_text(
        build_exchange_rates_text(),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{E.exchange} К обменнику",
                        callback_data="exchange_menu",
                    )
                ]
            ]
        ),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data == "exchange_buy")
async def exchange_buy_callback(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        return await callback.answer(
            "Обменник работает только в личке.", show_alert=True
        )
    data = await ensure_user_data_exists(str(callback.from_user.id))
    orders = list_p2p_exchange_orders("p2p_sell", 8)
    market_text = await render_exchange_p2p_orders("buy")
    rates = get_dynamic_exchange_rates(force_refresh=True)
    await callback.message.edit_text(
        f"{E.bank} <b>Покупка xPots</b>\n{gline()}\n"
        f"{E.up_trend} <b>Курс брокера:</b> 1 xPots = {format_balance(rates['buy_rate'])} rBits\n"
        f"{E.money} <b>Баланс:</b> {format_balance(data.get('rbits', 0))} rBits\n\n"
        f"{market_text}\n\n"
        f"<blockquote>{E.info} Можно использовать брокера командой <code>/exchange buy количество</code>, выкупить заявку игрока или создать свою заявку на покупку.</blockquote>",
        reply_markup=build_exchange_p2p_list_markup(orders, "buy"),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data == "exchange_sell")
async def exchange_sell_callback(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        return await callback.answer(
            "Обменник работает только в личке.", show_alert=True
        )
    data = await ensure_user_data_exists(str(callback.from_user.id))
    orders = list_p2p_exchange_orders("p2p_buy", 8)
    rates = get_dynamic_exchange_rates(force_refresh=True)
    await callback.message.edit_text(
        f"{E.exchange} <b>Продажа xPots</b>\n{gline()}\n"
        f"{E.down_trend} <b>Курс брокера:</b> 1 xPots = {format_balance(rates['sell_rate'])} rBits\n"
        f"{E.diamond} <b>xPots:</b> {format_balance(data.get('xpots', 0))}\n\n"
        f"{await render_exchange_p2p_orders('sell')}\n\n"
        f"<blockquote>{E.info} Можно использовать брокера командой <code>/exchange sell количество</code>, откликнуться на заявку игрока или создать свою заявку на продажу.</blockquote>",
        reply_markup=build_exchange_p2p_list_markup(orders, "sell"),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("exchange_manual:"))
async def exchange_manual_callback(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        return await callback.answer(
            "Обменник работает только в личке.", show_alert=True
        )
    side = str(callback.data or "").split(":")[-1]
    action = "buy" if side == "buy" else "sell"
    await callback.answer()
    await callback.message.answer(
        f"{E.pencil} <b>Ручной обмен</b>\n\n"
        f"<blockquote><code>/exchange {action} 5</code></blockquote>"
    )


@app_context.dp.callback_query(F.data.startswith("exchange_broker_menu:"))
async def exchange_broker_menu_callback(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        return await callback.answer(
            "Обменник работает только в личке.", show_alert=True
        )
    side = str(callback.data or "").split(":")[-1]
    data = await ensure_user_data_exists(str(callback.from_user.id))
    rates = get_dynamic_exchange_rates(force_refresh=True)
    if side == "buy":
        text = (
            f"{E.bank} <b>Покупка xPots у брокера</b>\n{gline()}\n"
            f"{E.up_trend} <b>Курс:</b> 1 xPots = {format_balance(rates['buy_rate'])} rBits\n"
            f"{E.money} <b>Баланс:</b> {format_balance(data.get('rbits', 0))} rBits\n\n"
            f"<blockquote>{E.info} Выбери готовый объём или используй <code>/exchange buy количество</code>.</blockquote>"
        )
    else:
        text = (
            f"{E.exchange} <b>Продажа xPots брокеру</b>\n{gline()}\n"
            f"{E.down_trend} <b>Курс:</b> 1 xPots = {format_balance(rates['sell_rate'])} rBits\n"
            f"{E.diamond} <b>xPots:</b> {format_balance(data.get('xpots', 0))}\n\n"
            f"<blockquote>{E.info} Выбери готовый объём или используй <code>/exchange sell количество</code>.</blockquote>"
        )
    await callback.message.edit_text(
        text,
        reply_markup=build_exchange_amount_markup(side, data),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("exchange_trade:"))
async def exchange_trade_callback(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        return await callback.answer(
            "Обменник работает только в личке.", show_alert=True
        )
    try:
        _, side, amount_raw = str(callback.data or "").split(":")
    except Exception:
        return await callback.answer()

    success, text = await apply_exchange_trade(
        str(callback.from_user.id), side, amount_raw
    )
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{E.exchange} Вернуться",
                        callback_data="exchange_menu",
                    )
                ]
            ]
        ),
    )
    await callback.answer(
        "Обмен выполнен." if success else "Обмен не выполнен.",
        show_alert=not success,
    )


@app_context.dp.callback_query(F.data == "exchange_p2p_my")
async def exchange_p2p_my_callback(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        return await callback.answer(
            "Обменник работает только в личке.", show_alert=True
        )
    orders = list_user_p2p_exchange_orders(str(callback.from_user.id))
    lines = [f"{E.calendar} <b>Мои заявки</b>", gline()]
    if not orders:
        lines.append(f"{E.info} <b>У тебя пока нет активных заявок.</b>")
    else:
        for order in orders[:10]:
            lines.append(
                f"<b>#{int(order['id'])}</b> {build_exchange_order_label(order)}"
            )
    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=build_exchange_my_orders_markup(orders),
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("exchange_p2p_create:"))
async def exchange_p2p_create_callback(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        return await callback.answer(
            "Обменник работает только в личке.", show_alert=True
        )
    side = str(callback.data or "").split(":")[-1]
    if side not in {"buy", "sell"}:
        return await callback.answer("Некорректные данные.", show_alert=True)
    EXCHANGE_PENDING_ACTIONS[int(callback.from_user.id)] = {
        "action": "create_order",
        "side": side,
    }
    action_text = "покупку" if side == "buy" else "продажу"
    reserve_text = "rBits" if side == "buy" else "xPots"
    await callback.message.answer(
        f"{E.pencil} <b>Новая заявка на {action_text}</b>\n{gline()}\n"
        f"Отправь цену и количество одним сообщением.\n"
        f"<blockquote>Формат: <code>3500 10</code>\n"
        f"Это значит цена 3500 rBits за 1 xPots и количество 10 xPots.\n"
        f"{E.info} Резерв будет удержан сразу в {reserve_text}.\n"
        f"Для отмены отправь <code>отмена</code>.</blockquote>"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("exchange_p2p_take:"))
async def exchange_p2p_take_callback(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        return await callback.answer(
            "Обменник работает только в личке.", show_alert=True
        )
    try:
        order_id = int(str(callback.data or "").split(":")[-1])
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)
    order = get_p2p_exchange_order(order_id)
    if not order:
        return await callback.answer("Заявка не найдена.", show_alert=True)
    if str(order["user_id"]) == str(callback.from_user.id):
        return await callback.answer("Это твоя заявка.", show_alert=True)
    EXCHANGE_PENDING_ACTIONS[int(callback.from_user.id)] = {
        "action": "take_order",
        "order_id": order_id,
    }
    await callback.message.answer(
        f"{E.pencil} <b>Сделка по заявке #{order_id}</b>\n{gline()}\n"
        f"{build_exchange_order_label(order)}\n\n"
        f"<blockquote>Отправь количество xPots или <code>все</code>.\n"
        f"Максимум: {format_balance(int(order.get('amount', 0) or 0))} xPots.\n"
        f"Для отмены отправь <code>отмена</code>.</blockquote>"
    )
    await callback.answer()


@app_context.dp.callback_query(F.data.startswith("exchange_p2p_cancel:"))
async def exchange_p2p_cancel_callback(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        return await callback.answer(
            "Обменник работает только в личке.", show_alert=True
        )
    try:
        order_id = int(str(callback.data or "").split(":")[-1])
    except Exception:
        return await callback.answer("Некорректные данные.", show_alert=True)
    success, text = await cancel_exchange_p2p_order(
        str(callback.from_user.id), order_id
    )
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{E.calendar} Мои заявки",
                        callback_data="exchange_p2p_my",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"{E.exchange} К обменнику",
                        callback_data="exchange_menu",
                    )
                ],
            ]
        ),
    )
    await callback.answer(
        "Заявка отменена." if success else "Не удалось отменить заявку.",
        show_alert=not success,
    )


@app_context.dp.message(lambda m: int(m.from_user.id) in EXCHANGE_PENDING_ACTIONS)
async def exchange_pending_message(message: Message):
    pending = EXCHANGE_PENDING_ACTIONS.get(int(message.from_user.id))
    if not pending:
        return

    text = str(message.text or "").strip()
    if text.lower() == "отмена":
        EXCHANGE_PENDING_ACTIONS.pop(int(message.from_user.id), None)
        return await message.answer(f"{E.no} <b>Действие отменено.</b>")

    action = str(pending.get("action") or "")
    if action == "create_order":
        parts = text.split()
        if len(parts) != 2:
            return await message.answer(
                f"{E.info} <b>Формат:</b> <code>цена количество</code>\n\n"
                f"<blockquote>Например: <code>3500 10</code></blockquote>"
            )
        success, response_text = await create_exchange_p2p_order(
            str(message.from_user.id),
            str(pending.get("side") or ""),
            parts[0],
            parts[1],
        )
        if success:
            EXCHANGE_PENDING_ACTIONS.pop(int(message.from_user.id), None)
        return await message.answer(response_text)

    if action == "take_order":
        amount_raw = "all" if text.lower() == "все" else text
        success, response_text = await execute_exchange_p2p_order(
            str(message.from_user.id),
            int(pending.get("order_id") or 0),
            amount_raw,
        )
        if success:
            EXCHANGE_PENDING_ACTIONS.pop(int(message.from_user.id), None)
        return await message.answer(response_text)


# ------------ ADMIN ------------ #


@app_context.dp.message(Command("exec"))
async def exec_command(message: Message, command: CommandObject):
    if message.from_user.id != app_context.THE_OWNER:
        return

    task = str(command.args or "").strip()
    if not task:
        return await message.reply("Использование: /exec [код]")

    env = {
        "asyncio": asyncio,
        "sqlite3": sqlite3,
        "json": json,
        "math": math,
        "re": re,
        "html": html,
        "Decimal": Decimal,
        "Any": Any,
        "app_context": app_context,
        "bot": getattr(message, "bot", None),
        "dp": app_context.dp,
        "message": message,
        "load_data": load_data,
        "load_existing_data": load_existing_data,
        "save_data": save_data,
        "handle_error": handle_error,
        "notify_user_event": notify_user_event,
        "format_balance": format_balance,
        "parse_bet_input": parse_bet_input,
        "gline": gline,
    }

    def _short(value: Any, limit: int = 3900) -> str:
        text = str(value)
        return text if len(text) <= limit else text[:limit] + "\n... (truncated)"

    append_app_log(
        kind="admin",
        user_id=message.from_user.id,
        username=message.from_user.username,
        text=f"Exec: {task[:200]}",
    )

    try:
        try:
            code = compile(task, "<exec>", "eval")
            buf = StringIO()
            with redirect_stdout(buf):
                result = eval(code, env)
                if asyncio.iscoroutine(result):
                    result = await result
            out = buf.getvalue()

            text = ""
            if out:
                text += "Вывод:\n" + escape(_short(out)) + "\n\n"
            text += "Результат:\n" + escape(_short(repr(result)))
            return await message.reply(f"<pre>{text}</pre>")
        except SyntaxError:
            pass

        func_code = "async def __ex():\n"
        for line in task.splitlines():
            func_code += "    " + line + "\n"

        exec(compile(func_code, "<exec>", "exec"), env)

        buf = StringIO()
        with redirect_stdout(buf):
            result = await env["__ex"]()

        out = buf.getvalue()
        text = ""
        if out:
            text += "Вывод:\n" + escape(_short(out)) + "\n\n"
        text += "Результат:\n" + escape(_short(repr(result)))
        await message.reply(f"<pre>{text}</pre>")
    except Exception:
        tb = traceback.format_exc()
        await message.reply(f"<pre>{escape(_short(tb))}</pre>")


@app_context.dp.message(F.text.lower().startswith("таймаут"))
async def timeout_handler(message: Message):
    if message.from_user.id not in SPECIAL_ADMINS:
        return
    if app_context.TECH_TIMEOUT:
        app_context.TECH_TIMEOUT = False
        _save_maintenance_state(False)
        await message.answer(f"{E.check_mark} <b>Режим технических работ отключен!</b>")
    else:
        app_context.TECH_TIMEOUT = True
        _save_maintenance_state(True)
        await message.answer(f"{E.no} <b>Режим технических работ включен!</b>")


@app_context.dp.message(
    lambda m: app_context.TECH_TIMEOUT and (m.from_user.id not in SPECIAL_ADMINS)
)
async def tech_timeout_handler(message: Message):
    await message.answer(f"{E.stop} <b>Ведутся технические работы, ожидайте</b>")
