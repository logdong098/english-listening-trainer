"""素材源 Fetcher 抽象基类

每个 fetcher 负责从特定来源获取学习素材，包括：
- 获取素材列表（RSS/频道/播放列表）
- 下载音频文件
- 获取/生成字幕（transcript）

关键设计：前期优先从素材源获取现成字幕，避免依赖 Whisper。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from pathlib import Path


@dataclass
class Material:
    """一条学习素材

    Attributes:
        title: 素材标题
        source_url: 原始链接
        audio_path: 下载后的音频文件路径
        transcript: 英文文本（从源站获取或 Whisper 生成）
        transcript_source: transcript 来源 ("manual" | "auto" | "whisper")
        duration: 音频时长（秒）
        stage: 所属学习阶段 (1-6)
        fetched_at: 获取时间
        extra: 额外元数据
    """
    title: str = ""
    source_url: str = ""
    audio_path: str = ""
    transcript: str = ""
    transcript_source: str = ""  # manual=人工字幕, auto=自动字幕, whisper=本地转录
    duration: int = 0
    stage: int = 1
    fetched_at: str = field(default_factory=lambda: datetime.now().isoformat())
    extra: dict = field(default_factory=dict)


class BaseFetcher(ABC):
    """素材源 Fetcher 抽象基类"""

    def __init__(self, config: dict, stage: int, proxy: dict = None):
        """初始化 fetcher

        Args:
            config: stages.yaml 中该 source 的配置
            stage: 所属学习阶段
            proxy: 代理配置 {"http": ..., "https": ...}
        """
        self.config = config
        self.stage = stage
        self.proxy = proxy
        self.source_type = config.get("type", "unknown")

    @abstractmethod
    def fetch_list(self, limit: int = 5) -> list[dict]:
        """获取最新的素材列表

        Args:
            limit: 获取数量

        Returns:
            素材元数据列表 [{"title", "url", "duration", ...}]
        """
        ...

    @abstractmethod
    def download(self, item: dict, audio_dir: str) -> Material:
        """下载素材（音频 + 字幕）

        Args:
            item: fetch_list 返回的素材元数据
            audio_dir: 音频保存目录

        Returns:
            Material 对象
        """
        ...

    def _build_proxy_args(self) -> dict:
        """构建代理参数（供 requests/yt-dlp 使用）"""
        if not self.proxy or not self.proxy.get("enabled"):
            return {}
        return {
            "http": self.proxy["http"],
            "https": self.proxy["https"],
        }

    def _fetch_feed(self, feed_url: str):
        """Fetch an RSS feed with the same proxy and timeout policy as pages."""
        import feedparser
        import requests

        response = requests.get(
            feed_url,
            proxies=self._build_proxy_args() or None,
            timeout=30,
            headers={"User-Agent": "EnglishListeningTrainer/1.0"},
        )
        response.raise_for_status()
        feed = feedparser.parse(response.content)
        if getattr(feed, "bozo", False) and not feed.entries:
            raise RuntimeError(f"RSS 解析失败: {feed_url}")
        return feed
