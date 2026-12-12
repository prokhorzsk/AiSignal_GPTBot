"""Anti-flood protection for aiogram 3 bots.

* Per-user sliding-window rate limit for messages and button presses: protects the
  bot (and paid APIs such as OpenAI) from spam, scripted abuse and cost attacks.
* Upper bound on incoming text length: oversized messages never reach handlers or
  LLM prompts.
* Users from ``exempt_user_ids`` (admins) are never throttled.

Usage::

    from throttling import setup_throttling
    setup_throttling(dp, exempt_user_ids=config.admin_ids)
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Any, Awaitable, Callable, Iterable

from aiogram import BaseMiddleware, Dispatcher
from aiogram.types import CallbackQuery, Message, TelegramObject

TOO_FAST_TEXT = "⏳ Слишком много запросов. Подождите немного и попробуйте снова."
TOO_LONG_TEXT = "✂️ Сообщение слишком длинное. Пожалуйста, сократите его."


class ThrottlingMiddleware(BaseMiddleware):
    def __init__(
        self,
        limit: int = 8,
        window: float = 10.0,
        max_text_length: int = 4000,
        exempt_user_ids: Iterable[int] = (),
    ) -> None:
        self.limit = limit
        self.window = window
        self.max_text_length = max_text_length
        self.exempt = {int(x) for x in exempt_user_ids}
        self._hits: dict[int, deque[float]] = defaultdict(deque)
        self._warned_at: dict[int, float] = {}

    def _is_flooding(self, user_id: int) -> bool:
        now = time.monotonic()
        hits = self._hits[user_id]
        while hits and now - hits[0] > self.window:
            hits.popleft()
        hits.append(now)
        if len(self._hits) > 50_000:  # keep memory bounded
            self._hits = defaultdict(deque, {k: v for k, v in self._hits.items() if v and now - v[-1] <= self.window})
        return len(hits) > self.limit

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user is None or user.id in self.exempt:
            return await handler(event, data)

        if self._is_flooding(user.id):
            now = time.monotonic()
            if now - self._warned_at.get(user.id, 0) > self.window:
                self._warned_at[user.id] = now
                if isinstance(event, CallbackQuery):
                    await event.answer(TOO_FAST_TEXT, show_alert=False)
                elif isinstance(event, Message):
                    await event.answer(TOO_FAST_TEXT)
            elif isinstance(event, CallbackQuery):
                await event.answer()
            return None

        if isinstance(event, Message):
            text = event.text or event.caption or ""
            if len(text) > self.max_text_length:
                await event.answer(TOO_LONG_TEXT)
                return None

        return await handler(event, data)


def setup_throttling(dp: Dispatcher, **kwargs: Any) -> ThrottlingMiddleware:
    """Register the same middleware instance for messages and callback queries."""
    middleware = ThrottlingMiddleware(**kwargs)
    dp.message.outer_middleware(middleware)
    dp.callback_query.outer_middleware(middleware)
    return middleware
