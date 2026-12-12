import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
import types

import bot.throttling as throttling
from bot.throttling import ThrottlingMiddleware


class FakeMessage:
    def __init__(self, user_id, text="hi"):
        self.from_user = types.SimpleNamespace(id=user_id)
        self.text = text
        self.caption = None
        self.answers = []

    async def answer(self, text, **kwargs):
        self.answers.append(text)


async def _run(mw, event):
    throttling.Message = FakeMessage  # treat the fake as aiogram Message

    called = []

    async def handler(e, data):
        called.append(e)
        return "ok"

    await mw(handler, event, {})
    return bool(called)


def test_blocks_flood_and_allows_admin():
    mw = ThrottlingMiddleware(limit=3, window=60, exempt_user_ids=[1])
    results = [asyncio.run(_run(mw, FakeMessage(2))) for _ in range(5)]
    assert results == [True, True, True, False, False]
    assert all(asyncio.run(_run(mw, FakeMessage(1))) for _ in range(10))


def test_rejects_too_long_text():
    mw = ThrottlingMiddleware(max_text_length=10)
    msg = FakeMessage(3, "x" * 11)
    assert asyncio.run(_run(mw, msg)) is False
    assert msg.answers
