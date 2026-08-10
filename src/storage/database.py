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
                    status TEXT DEFAULT 'pending', -- pending, processing, ready, failed
                    created_at TEXT DEFAULT (datetime('now', 'localtime'))
                );

                -- 听写记录表
                CREATE TABLE IF NOT EXISTS dictations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lesson_id INTEGER NOT NULL,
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
                    activity TEXT NOT NULL,      -- listened, dictated, shadowed, retold
                    created_at TEXT DEFAULT (datetime('now', 'localtime')),
                    FOREIGN KEY (lesson_id) REFERENCES lessons(id)
                );

                -- 用户设置表
                CREATE TABLE IF NOT EXISTS user_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
            """)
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
                    "SELECT * FROM lessons WHERE stage = ? AND status = 'ready' ORDER BY id DESC LIMIT 1",
                    (stage,)
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM lessons WHERE status = 'ready' ORDER BY id DESC LIMIT 1"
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
                       diff_result: dict, accuracy: float) -> int:
        """保存听写记录"""
        with self._get_conn() as conn:
            cursor = conn.execute(
                """INSERT INTO dictations (lesson_id, learner_text, diff_result, accuracy)
                   VALUES (?, ?, ?, ?)""",
                (lesson_id, learner_text, json.dumps(diff_result, ensure_ascii=False), accuracy)
            )
            conn.commit()
            return cursor.lastrowid

    def get_dictation_history(self, lesson_id: int) -> list[dict]:
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM dictations WHERE lesson_id = ? ORDER BY id DESC",
                (lesson_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    # ============================================================
    # 进度相关
    # ============================================================

    def record_activity(self, lesson_id: int, activity: str):
        """记录学习活动"""
        with self._get_conn() as conn:
            conn.execute(
                "INSERT INTO progress (lesson_id, activity) VALUES (?, ?)",
                (lesson_id, activity)
            )
            conn.commit()

    def get_stats(self) -> dict:
        """获取学习统计"""
        with self._get_conn() as conn:
            total_lessons = conn.execute("SELECT COUNT(*) as c FROM lessons WHERE status = 'ready'").fetchone()["c"]
            total_dictations = conn.execute("SELECT COUNT(*) as c FROM dictations").fetchone()["c"]
            avg_accuracy = conn.execute("SELECT AVG(accuracy) as a FROM dictations").fetchone()["a"]

            return {
                "total_lessons": total_lessons,
                "total_dictations": total_dictations,
                "avg_accuracy": round(avg_accuracy, 2) if avg_accuracy else 0,
            }

    # ============================================================
    # 设置相关
    # ============================================================

    def get_setting(self, key: str, default: str = None) -> Optional[str]:
        with self._get_conn() as conn:
            row = conn.execute("SELECT value FROM user_settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str):
        with self._get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO user_settings (key, value) VALUES (?, ?)",
                (key, value)
            )
            conn.commit()
