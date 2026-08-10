"""YouTube Fetcher

从 YouTube 获取素材。
- 使用 yt-dlp 下载音频
- 优先获取 YouTube 自动字幕或人工字幕
- 获取不到字幕时，标记为需要 Whisper 转录

适用于: CNN 10, NPR, BBC Podcasts, 任意 YouTube 频道
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Optional

from .base import BaseFetcher, Material


class YouTubeFetcher(BaseFetcher):
    """YouTube Fetcher (基于 yt-dlp)"""

    def fetch_list(self, limit: int = 5) -> list[dict]:
        """获取频道/播放列表最新视频列表"""
        url = self.config.get("url", "")
        playlist = self.config.get("playlist", "")

        target = playlist or url
        if not target:
            raise ValueError("YouTube fetcher 配置缺少 url 或 playlist")

        # 使用 yt-dlp 获取视频列表（不下载）
        cmd = [
            "yt-dlp",
            "--flat-playlist",
            "--print", "%(title)s\t%(url)s\t%(duration)s",
            "--playlist-end", str(limit),
            target,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            raise RuntimeError(f"yt-dlp 获取列表失败: {result.stderr}")

        items = []
        for line in result.stdout.strip().split("\n"):
            if not line:
                continue
            parts = line.split("\t")
            title = parts[0] if len(parts) > 0 else ""
            video_url = parts[1] if len(parts) > 1 else ""
            duration = int(parts[2]) if len(parts) > 2 and parts[2] != "NA" else 0
            items.append({
                "title": title,
                "url": video_url,
                "duration": duration,
            })
        return items[:limit]

    def download(self, item: dict, audio_dir: str) -> Material:
        """下载 YouTube 音频 + 字幕

        策略:
        1. 下载音频 (bestaudio 格式)
        2. 优先下载人工字幕 (manual)
        3. 其次自动字幕 (auto)
        4. 都没有则标记为需要 Whisper
        """
        url = item.get("url", "")
        if not url:
            raise ValueError("素材 item 缺少 url")

        Path(audio_dir).mkdir(parents=True, exist_ok=True)
        title_safe = re.sub(r'[^\w\-]', '_', item.get("title", "youtube_audio"))[:80]
        output_template = str(Path(audio_dir) / f"{title_safe}.%(ext)s")

        # yt-dlp 下载音频 + 字幕
        cmd = [
            "yt-dlp",
            "-f", "bestaudio[ext=m4a]/bestaudio/best",
            "-x", "--audio-format", "mp3",
            "-o", output_template,
            # 下载字幕: 优先人工字幕，其次自动字幕
            "--write-subs", "--write-auto-subs",
            "--sub-langs", "en",
            "--sub-format", "vtt/srt/best",
            "--skip-download",  # 先只下载字幕试试？不，我们也要音频
        ]
        # 移除 --skip-download，实际需要下载音频
        cmd = [
            "yt-dlp",
            "-f", "bestaudio[ext=m4a]/bestaudio/best",
            "-x", "--audio-format", "mp3",
            "-o", output_template,
            "--write-subs", "--write-auto-subs",
            "--sub-langs", "en",
            "--sub-format", "vtt/srt/best",
            "--no-progress",
            url,
        ]

        proxy_args = self._build_proxy_args()
        if proxy_args:
            cmd.extend(["--proxy", proxy_args.get("https", "")])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode != 0:
            raise RuntimeError(f"yt-dlp 下载失败: {result.stderr}")

        # 找到下载的文件
        audio_path = str(Path(audio_dir) / f"{title_safe}.mp3")
        if not Path(audio_path).exists():
            # 尝试其他扩展名
            for ext in [".m4a", ".webm", ".opus"]:
                alt_path = str(Path(audio_dir) / f"{title_safe}{ext}")
                if Path(alt_path).exists():
                    audio_path = alt_path
                    break

        # 解析字幕文件
        transcript = ""
        transcript_source = ""
        for ext in [".en.vtt", ".en.srt", ".vtt", ".srt"]:
            sub_path = Path(audio_dir) / f"{title_safe}{ext}"
            if sub_path.exists():
                transcript = self._parse_subtitle(str(sub_path))
                transcript_source = "auto" if "auto" in ext else "manual"
                break

        if not transcript:
            transcript_source = "whisper"  # 标记为需要 Whisper 转录

        return Material(
            title=item.get("title", ""),
            source_url=url,
            audio_path=audio_path,
            transcript=transcript,
            transcript_source=transcript_source,
            duration=item.get("duration", 0),
            stage=self.stage,
        )

    def _parse_subtitle(self, sub_path: str) -> str:
        """解析 VTT/SRT 字幕文件为纯文本"""
        with open(sub_path, "r", encoding="utf-8") as f:
            content = f.read()

        lines = content.split("\n")
        text_lines = []
        seen = set()

        for line in lines:
            line = line.strip()
            # 跳过 VTT 头部、时间码、序号、空行
            if not line:
                continue
            if line.startswith("WEBVTT"):
                continue
            if re.match(r'^\d+$', line):  # SRT 序号
                continue
            if "-->" in line:  # 时间码
                continue
            if line.startswith("<"):  # HTML 标签
                line = re.sub(r'<[^>]+>', '', line)
            if line in seen:  # 去重（VTT 常有重复行）
                continue
            seen.add(line)
            text_lines.append(line)

        return " ".join(text_lines)
