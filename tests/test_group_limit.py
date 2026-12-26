"""Searches only score 2-4 people, so the bot must refuse a fifth member."""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import src.utils.compat  # noqa

import telegram_bot


def _members(count):
    return [
        {"telegram_id": str(i), "label": f"Person {i}", "origins": ["BGY"]}
        for i in range(1, count + 1)
    ]


class _FakeStore:
    def __init__(self, group, members):
        self.group = group
        self.members = members

    def get_group(self, gid):
        return self.group

    def get_group_by_invite(self, code):
        return self.group

    def get_group_members(self, gid):
        return self.members

    def join_group(self, *args, **kwargs):
        raise AssertionError("full group must not accept another member")


class _Message:
    def __init__(self):
        self.sent = []

    async def reply_text(self, text, **kwargs):
        self.sent.append(text)


class _Update:
    def __init__(self):
        self.effective_user = type("User", (), {"id": 999})()
        self.effective_message = _Message()


def test_launch_search_refuses_a_group_over_four(monkeypatch):
    shown = {}

    async def fake_show(update, context, text, rows=None):
        shown["text"] = text
        shown["rows"] = rows

    monkeypatch.setattr(telegram_bot, "Storage",
                        lambda: _FakeStore({"id": "g1", "name": "Crew"},
                                           _members(5)))
    monkeypatch.setattr(telegram_bot, "_show", fake_show)

    asyncio.run(telegram_bot.launch_search(_Update(), None, "g1"))

    assert "at most 4" in shown["text"]
    assert shown["rows"]


def test_join_link_refused_when_group_is_full(monkeypatch):
    store = _FakeStore({"id": "g1", "name": "Crew"}, _members(4))
    monkeypatch.setattr(telegram_bot, "Storage", lambda: store)
    update = _Update()

    asyncio.run(telegram_bot._start_join(update, None, "code"))

    assert update.effective_message.sent
    assert "already has 4 people" in update.effective_message.sent[0]


def test_adding_a_friend_stops_at_four(monkeypatch):
    shown = {}

    async def fake_show(update, context, text, rows=None):
        shown["text"] = text

    monkeypatch.setattr(telegram_bot, "Storage",
                        lambda: _FakeStore({"id": "g1", "name": "Crew"},
                                           _members(4)))
    monkeypatch.setattr(telegram_bot, "_show", fake_show)

    asyncio.run(telegram_bot.start_add_friend(_Update(), None, "g1"))

    assert "already has 4 people" in shown["text"]


def test_finish_airports_refuses_added_friend_when_full(monkeypatch):
    store = _FakeStore({"id": "g1", "name": "Crew"}, _members(4))
    monkeypatch.setattr(telegram_bot, "Storage", lambda: store)
    update = _Update()

    asyncio.run(telegram_bot._finish_airports(
        update, None, ["VIE"], "addfriend", "g1", None, "New Friend"))

    assert update.effective_message.sent
    assert "already has 4 people" in update.effective_message.sent[0]


def test_finish_join_refuses_when_group_filled_meanwhile(monkeypatch):
    store = _FakeStore({"id": "g1", "name": "Crew"}, _members(4))
    monkeypatch.setattr(telegram_bot, "Storage", lambda: store)
    update = _Update()

    asyncio.run(telegram_bot._finish_airports(
        update, None, ["VIE"], "join", "g1", None))

    assert update.effective_message.sent
    assert "already has 4 people" in update.effective_message.sent[0]
