"""SQLite 数据库管理

存储学习进度、课程记录、听写历史。
"""

from __future__ import annotations

import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Optional


class Database:
    """SQLite 数据库管理器"""

    def __init__(self, db_path: str = "data/trainer.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self):
        """初始化数据库表"""
        with self._get_conn() as conn:
            conn.executescript("""
                -- 课程表
                CREATE TABLE IF NOT EXISTS lessons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    source_url TEXT,
                    audio_path TEXT,
                    lesson_path TEXT,           -- lesson.json 路径
                    stage INTEGER DEFAULT 1,
                    transcript_source TEXT,      -- manual, auto, whisper
                    status TEXT DEFAULT 'pending', -- pending, processing, ready, partial, failed
                    created_at TEXT DEFAULT (datetime('now', 'localtime'))
                );

                -- 听写记录表
                CREATE TABLE IF NOT EXISTS dictations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lesson_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    learner_text TEXT NOT NULL,
                    diff_result TEXT,           -- JSON 格式的 diff 结果
                    accuracy REAL DEFAULT 0,
                    created_at TEXT DEFAULT (datetime('now', 'localtime')),
                    FOREIGN KEY (lesson_id) REFERENCES lessons(id)
                );

                -- 学习者进度表
                CREATE TABLE IF NOT EXISTS progress (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lesson_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    activity TEXT NOT NULL,      -- listened, dictated, shadowed, retold
                    created_at TEXT DEFAULT (datetime('now', 'localtime')),
                    FOREIGN KEY (lesson_id) REFERENCES lessons(id)
                );

                -- 用户设置表
                CREATE TABLE IF NOT EXISTS user_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );

                -- Extracted expressions used for lightweight spaced review.
                CREATE TABLE IF NOT EXISTS review_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lesson_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    phrase TEXT NOT NULL,
                    meaning TEXT NOT NULL DEFAULT '',
                    usage TEXT NOT NULL DEFAULT '',
                    due_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    interval_days INTEGER NOT NULL DEFAULT 0,
                    repetitions INTEGER NOT NULL DEFAULT 0,
                    last_reviewed_at TEXT,
                    UNIQUE (lesson_id, phrase, user_id),
                    FOREIGN KEY (lesson_id) REFERENCES lessons(id)
                );
            """)
            for table, column in (("dictations", "user_id"), ("progress", "user_id"), ("review_items", "user_id")):
                columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
                if column not in columns:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0")
            conn.commit()

    # ============================================================
    # 课程相关
    # ============================================================

    def save_lesson(self, title: str, source_url: str, audio_path: str,
                    lesson_path: str, stage: int, transcript_source: str,
                    status: str = "ready") -> int:
        """保存课程记录，返回 lesson_id"""
        with self._get_conn() as conn:
            cursor = conn.execute(
                """INSERT INTO lessons (title, source_url, audio_path, lesson_path, stage, transcript_source, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (title, source_url, audio_path, lesson_path, stage, transcript_source, status)
            )
            conn.commit()
            return cursor.lastrowid

    def get_lesson(self, lesson_id: int) -> Optional[dict]:
        with self._get_conn() as conn:
            row = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
            return dict(row) if row else None

    def get_latest_lesson(self, stage: int = None) -> Optional[dict]:
        """获取最新的课程"""
        with self._get_conn() as conn:
            if stage:
                row = conn.execute(
                    "SELECT * FROM lessons WHERE stage = ? AND status IN ('ready', 'partial') ORDER BY id DESC LIMIT 1",
                    (stage,)
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM lessons WHERE status IN ('ready', 'partial') ORDER BY id DESC LIMIT 1"
                ).fetchone()
            return dict(row) if row else None

    def list_lessons(self, stage: int = None, limit: int = 10) -> list[dict]:
        with self._get_conn() as conn:
            if stage:
                rows = conn.execute(
                    "SELECT * FROM lessons WHERE stage = ? ORDER BY id DESC LIMIT ?",
                    (stage, limit)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM lessons ORDER BY id DESC LIMIT ?",
                    (limit,)
                ).fetchall()
            return [dict(r) for r in rows]

    # ============================================================
    # 听写相关
    # ============================================================

    def save_dictation(self, lesson_id: int, learner_text: str,
                       diff_result: dict, accuracy: float, user_id: int = 0) -> int:
        """保存听写记录"""
        with self._get_conn() as conn:
            cursor = conn.execute(
                """INSERT INTO dictations (lesson_id, user_id, learner_text, diff_result, accuracy)
                   VALUES (?, ?, ?, ?, ?)""",
                (lesson_id, user_id, learner_text, json.dumps(diff_result, ensure_ascii=False), accuracy)
            )
            conn.commit()
            return cursor.lastrowid

    def get_dictation_history(self, lesson_id: int, user_id: int | None = None) -> list[dict]:
        with self._get_conn() as conn:
            query = "SELECT * FROM dictations WHERE lesson_id = ?"
            params: list = [lesson_id]
            if user_id is not None:
                query += " AND user_id = ?"
                params.append(user_id)
            rows = conn.execute(query + " ORDER BY id DESC", params).fetchall()
            return [dict(r) for r in rows]

    # ============================================================
    # 进度相关
    # ============================================================

    def record_activity(self, lesson_id: int, activity: str, user_id: int = 0):
        """记录学习活动"""
        with self._get_conn() as conn:
            conn.execute(
                "INSERT INTO progress (lesson_id, user_id, activity) VALUES (?, ?, ?)",
                (lesson_id, user_id, activity)
            )
            conn.commit()

    def get_today_activities(self, lesson_id: int, user_id: int = 0) -> set[str]:
        """Return activities completed for this lesson today."""
        with self._get_conn() as conn:
            rows = conn.execute(
                """SELECT DISTINCT activity FROM progress
                   WHERE lesson_id = ? AND user_id = ?
                     AND date(created_at) = date('now', 'localtime')""",
                (lesson_id, user_id),
            ).fetchall()
            return {row["activity"] for row in rows}

    def save_review_items(self, lesson_id: int, expressions: list[dict], user_id: int = 0) -> int:
        """Persist unique lesson expressions for later review."""
        saved = 0
        with self._get_conn() as conn:
            for expression in expressions:
                phrase = str(expression.get("phrase", "")).strip()
                if not phrase:
                    continue
                cursor = conn.execute(
                    """INSERT OR IGNORE INTO review_items (lesson_id, user_id, phrase, meaning, usage)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        lesson_id,
                        user_id,
                        phrase,
                        str(expression.get("meaning", "")),
                        str(expression.get("usage", "")),
                    ),
                )
                saved += cursor.rowcount
            conn.commit()
        return saved

    def get_due_review_items(self, limit: int = 10, user_id: int | None = None) -> list[dict]:
        """Get review items whose scheduled date has arrived."""
        with self._get_conn() as conn:
            query = """SELECT review_items.*, lessons.title
                       FROM review_items JOIN lessons ON lessons.id = review_items.lesson_id
                       WHERE due_at <= datetime('now', 'localtime')"""
            params: list = []
            if user_id is not None:
                query += " AND review_items.user_id = ?"
                params.append(user_id)
            query += " ORDER BY due_at ASC, review_items.id ASC LIMIT ?"
            params.append(limit)
            rows = conn.execute(query, params).fetchall()
            return [dict(row) for row in rows]

    def review_item(self, item_id: int, remembered: bool, user_id: int | None = None) -> bool:
        """Record a recall result using a small, transparent interval schedule."""
        with self._get_conn() as conn:
            query = "SELECT repetitions, interval_days FROM review_items WHERE id = ?"
            params: list = [item_id]
            if user_id is not None:
                query += " AND user_id = ?"
                params.append(user_id)
            row = conn.execute(query, params).fetchone()
            if not row:
                return False
            repetitions = row["repetitions"] + 1 if remembered else 0
            interval = (
                1 if not remembered or row["interval_days"] == 0
                else min(row["interval_days"] * 2, 30)
            )
            conn.execute(
                """UPDATE review_items
                   SET repetitions = ?, interval_days = ?,
                       due_at = datetime('now', 'localtime', ? || ' days'),
                       last_reviewed_at = datetime('now', 'localtime')
                   WHERE id = ?""",
                (repetitions, interval, interval, item_id),
            )
            conn.commit()
            return True

    def get_stats(self, user_id: int | None = None) -> dict:
        """获取学习统计"""
        with self._get_conn() as conn:
            dictation_filter = ""
            params: tuple = ()
            if user_id is not None:
                dictation_filter = " WHERE user_id = ?"
                params = (user_id,)
            total_lessons = conn.execute("SELECT COUNT(*) as c FROM lessons WHERE status IN ('ready', 'partial')").fetchone()["c"]
            total_dictations = conn.execute("SELECT COUNT(*) as c FROM dictations" + dictation_filter, params).fetchone()["c"]
            avg_accuracy = conn.execute("SELECT AVG(accuracy) as a FROM dictations" + dictation_filter, params).fetchone()["a"]

            return {
                "total_lessons": total_lessons,
                "total_dictations": total_dictations,
                "avg_accuracy": round(avg_accuracy, 2) if avg_accuracy else 0,
            }

    # ============================================================
    # 设置相关
    # ============================================================

    def get_setting(self, key: str, default: str = None, user_id: int | None = None) -> Optional[str]:
        with self._get_conn() as conn:
            scoped_key = f"user:{user_id}:{key}" if user_id is not None else key
            row = conn.execute("SELECT value FROM user_settings WHERE key = ?", (scoped_key,)).fetchone()
            if not row and user_id is not None:
                row = conn.execute("SELECT value FROM user_settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str, user_id: int | None = None):
        with self._get_conn() as conn:
            key = f"user:{user_id}:{key}" if user_id is not None else key
            conn.execute(
                "INSERT OR REPLACE INTO user_settings (key, value) VALUES (?, ?)",
                (key, value)
            )
            conn.commit()
