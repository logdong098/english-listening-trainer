"""Database regression tests for course progress and spaced review."""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.storage.database import Database
from src.storage.file_manager import safe_stem


def test_review_items_are_scheduled_and_rescheduled():
    with tempfile.TemporaryDirectory() as directory:
        db = Database(str(Path(directory) / "trainer.db"))
        lesson_id = db.save_lesson("Title", "https://example.com/1", "", "", 1, "manual")
        assert db.save_review_items(
            lesson_id,
            [{"phrase": "look up", "meaning": "查找", "usage": "look up a word"}],
        ) == 1
        item = db.get_due_review_items()[0]
        assert db.review_item(item["id"], remembered=True)
        assert db.get_due_review_items() == []


def test_same_title_different_source_gets_different_stem():
    assert safe_stem("Same title", "https://example.com/1") != safe_stem(
        "Same title", "https://example.com/2"
    )


def test_user_progress_and_review_are_isolated():
    with tempfile.TemporaryDirectory() as directory:
        db = Database(str(Path(directory) / "trainer.db"))
        lesson_id = db.save_lesson("Title", "https://example.com/2", "", "", 1, "manual")
        db.record_activity(lesson_id, "listened", user_id=101)
        db.record_activity(lesson_id, "shadowed", user_id=202)
        assert db.get_today_activities(lesson_id, user_id=101) == {"listened"}
        assert db.get_today_activities(lesson_id, user_id=202) == {"shadowed"}
        db.save_review_items(lesson_id, [{"phrase": "follow through"}], user_id=101)
        db.save_review_items(lesson_id, [{"phrase": "follow through"}], user_id=202)
        assert len(db.get_due_review_items(user_id=101)) == 1
        assert len(db.get_due_review_items(user_id=202)) == 1


if __name__ == "__main__":
    test_review_items_are_scheduled_and_rescheduled()
    test_same_title_different_source_gets_different_stem()
    test_user_progress_and_review_are_isolated()
    print("All database tests passed")
