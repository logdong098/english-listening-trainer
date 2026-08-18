"""Regression test for automatically fetching a missing daily lesson."""

import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import run
from src.bot.telegram_bot import EnglishTrainerBot


class FakeDatabase:
    def __init__(self):
        self.lesson = None
        self.activities = []

    def get_latest_lesson(self, stage):
        return self.lesson

    def record_activity(self, lesson_id, activity, user_id=0):
        self.activities.append((lesson_id, activity, user_id))

    def get_today_activities(self, lesson_id, user_id=0):
        return {"listened"}


class FakeMessage:
    def __init__(self):
        self.replies = []

    async def reply_text(self, text, **kwargs):
        self.replies.append(text)

    async def reply_audio(self, **kwargs):
        raise AssertionError("The fake lesson intentionally has no audio file")


class FakeUpdate:
    def __init__(self):
        self.effective_user = type("User", (), {"id": 123})()
        self.message = FakeMessage()


def test_today_fetches_material_when_database_is_empty():
    bot = EnglishTrainerBot.__new__(EnglishTrainerBot)
    bot.config_path = "/tmp/settings.yaml"
    bot.db = FakeDatabase()
    bot._fetch_lock = asyncio.Lock()
    bot._is_allowed = lambda user_id: True
    bot._get_stage = lambda user_id: 2
    bot._get_stage_config = lambda stage: {}
    bot._seed_user_review_items = lambda lesson, user_id: None

    original_fetch = run.cmd_fetch
    called_with = []

    def fake_fetch(stage, config_path):
        called_with.append((stage, config_path))
        bot.db.lesson = {
            "id": 7,
            "title": "Fetched lesson",
            "stage": stage,
            "audio_path": "",
            "lesson_path": "",
        }

    run.cmd_fetch = fake_fetch
    update = FakeUpdate()
    try:
        asyncio.run(bot.cmd_today(update, None))
    finally:
        run.cmd_fetch = original_fetch

    assert called_with == [(2, "/tmp/settings.yaml")]
    assert bot.db.activities == [(7, "listened", 123)]
    assert "正在自动抓取" in update.message.replies[0]
    assert all("python run.py fetch" not in reply for reply in update.message.replies)


if __name__ == "__main__":
    test_today_fetches_material_when_database_is_empty()
    print("Bot /today auto-fetch test passed")
