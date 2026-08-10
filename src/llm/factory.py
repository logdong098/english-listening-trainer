"""LLM Provider 工厂

根据 settings.yaml 中的配置创建对应的 LLM Provider 实例。
支持运行时切换 provider。

用法:
    from src.llm.factory import LLMFactory

    factory = LLMFactory()
    llm = factory.get_provider()
    response = llm.chat([{"role": "user", "content": "Hello"}])

切换 provider:
    factory = LLMFactory()
    llm = factory.get_provider("zhipu")  # 临时使用智谱
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml

from .base import BaseLLMProvider
from .openai_provider import OpenAIProvider
from .anthropic_provider import AnthropicProvider
from .local_provider import LocalProvider
from .hermes_provider import HermesProvider


# provider 名称 → 类的映射，方便扩展
PROVIDER_REGISTRY = {
    "openai": OpenAIProvider,
    "zhipu": OpenAIProvider,       # 智谱 GLM 使用 OpenAI 兼容格式
    "qwen": OpenAIProvider,        # 通义千问使用 OpenAI 兼容格式
    "deepseek": OpenAIProvider,    # DeepSeek 使用 OpenAI 兼容格式
    "anthropic": AnthropicProvider,
    "local": LocalProvider,
    "hermes": HermesProvider,      # 复用 Hermes 内置凭证
}


class LLMFactory:
    """LLM Provider 工厂"""

    def __init__(self, config_path: str = "config/settings.yaml"):
        """初始化工厂

        Args:
            config_path: settings.yaml 的路径
        """
        self.config_path = config_path
        self._config: Optional[dict] = None
        self._providers: dict[str, BaseLLMProvider] = {}  # 缓存

    def _load_config(self) -> dict:
        """加载配置文件"""
        if self._config is None:
            path = Path(self.config_path)
            if not path.exists():
                raise FileNotFoundError(f"配置文件不存在: {path}")
            with open(path, "r", encoding="utf-8") as f:
                self._config = yaml.safe_load(f)
        return self._config

    def get_provider(self, provider_name: str = None) -> BaseLLMProvider:
        """获取 LLM Provider 实例

        Args:
            provider_name: provider 名称 (openai/zhipu/anthropic/local)
                          不传则使用 settings.yaml 中配置的默认 provider

        Returns:
            BaseLLMProvider 实例

        Raises:
            ValueError: 未知的 provider 名称
        """
        config = self._load_config()
        llm_config = config.get("settings", {}).get("llm", {})

        name = provider_name or llm_config.get("provider", "openai")

        # 返回缓存实例
        if name in self._providers:
            return self._providers[name]

        # 查找 provider 类
        if name not in PROVIDER_REGISTRY:
            raise ValueError(
                f"未知的 LLM provider: '{name}'。"
                f"支持的 provider: {list(PROVIDER_REGISTRY.keys())}"
            )

        provider_cls = PROVIDER_REGISTRY[name]
        provider_config = llm_config.get(name, {})

        instance = provider_cls(provider_config)
        self._providers[name] = instance
        return instance

    def list_providers(self) -> list[str]:
        """列出所有支持的 provider"""
        return list(PROVIDER_REGISTRY.keys())
