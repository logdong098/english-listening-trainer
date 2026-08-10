"""文件管理器

统一管理音频、transcript、课程文件的存储路径。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional


class FileManager:
    """文件管理器"""

    def __init__(self, data_dir: str = "data"):
        self.data_dir = Path(data_dir)
        self.audio_dir = self.data_dir / "audio"
        self.transcript_dir = self.data_dir / "transcripts"
        self.lesson_dir = self.data_dir / "lessons"

        # 确保目录存在
        for d in [self.data_dir, self.audio_dir, self.transcript_dir, self.lesson_dir]:
            d.mkdir(parents=True, exist_ok=True)

    def get_audio_path(self, filename: str) -> str:
        return str(self.audio_dir / filename)

    def get_transcript_path(self, filename: str) -> str:
        if not filename.endswith(".json"):
            filename += ".json"
        return str(self.transcript_dir / filename)

    def get_lesson_path(self, filename: str) -> str:
        if not filename.endswith(".json"):
            filename += ".json"
        return str(self.lesson_dir / filename)

    def save_transcript(self, filename: str, transcript: str, source: str = "") -> str:
        """保存 transcript 到文件"""
        path = self.get_transcript_path(filename)
        data = {
            "transcript": transcript,
            "source": source,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return path

    def load_transcript(self, filename: str) -> str:
        """从文件加载 transcript"""
        path = self.get_transcript_path(filename)
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("transcript", "")

    def list_lessons(self) -> list[str]:
        """列出所有课程文件"""
        return [str(f) for f in self.lesson_dir.glob("*.json")]
