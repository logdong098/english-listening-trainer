"""Fetcher 工厂

根据 source type 创建对应的 fetcher 实例。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml

from .base import BaseFetcher
from .voa_fetcher import VOAFetcher
from .bbc_fetcher import BBCFetcher
from .youtube_fetcher import YouTubeFetcher


FETCHER_REGISTRY = {
    "voa": VOAFetcher,
    "bbc": BBCFetcher,
    "youtube": YouTubeFetcher,
}


class FetcherFactory:
    """Fetcher 工厂"""

    def __init__(self, config_path: str = "config/settings.yaml"):
        self.config_path = config_path
        self._settings: Optional[dict] = None

    def _load_settings(self) -> dict:
        if self._settings is None:
            path = Path(self.config_path)
            if not path.exists():
                raise FileNotFoundError(f"配置文件不存在: {path}")
            with open(path, "r", encoding="utf-8") as f:
                self._settings = yaml.safe_load(f)
        return self._settings

    def get_fetcher(self, source_config: dict, stage: int) -> BaseFetcher:
        """根据 source 配置创建 fetcher

        Args:
            source_config: stages.yaml 中单个 source 的配置
            stage: 所属学习阶段

        Returns:
            BaseFetcher 实例
        """
        settings = self._load_settings()
        proxy = settings.get("settings", {}).get("proxy", {})

        source_type = source_config.get("type", "unknown")
        if source_type not in FETCHER_REGISTRY:
            raise ValueError(
                f"未知的 source type: '{source_type}'。"
                f"支持的类型: {list(FETCHER_REGISTRY.keys())}"
            )

        fetcher_cls = FETCHER_REGISTRY[source_type]
        return fetcher_cls(source_config, stage, proxy)

    def get_stage_config(self, stage: int) -> dict:
        """获取指定阶段的配置"""
        settings = self._load_settings()
        stages_path = Path("config/stages.yaml")
        with open(stages_path, "r", encoding="utf-8") as f:
            stages_config = yaml.safe_load(f)

        stage_key = f"stage{stage}"
        if stage_key not in stages_config.get("stages", {}):
            raise ValueError(f"阶段 {stage} 不存在")

        return stages_config["stages"][stage_key]
