"""LLM Provider 抽象基类

所有 LLM provider 实现统一接口：
- chat(): 单轮对话
- chat_with_json(): 对话并返回 JSON 结构化结果
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class LLMResponse:
    """LLM 响应的统一数据结构"""
    content: str
    raw: Any = None  # 原始响应对象，供调试使用


class BaseLLMProvider(ABC):
    """LLM Provider 抽象基类

    子类需要实现:
        - chat(messages, temperature, max_tokens) -> LLMResponse
        - chat_with_json(messages, temperature, max_tokens) -> dict
    """

    def __init__(self, config: dict):
        """初始化 provider

        Args:
            config: settings.yaml 中 llm.<provider_name> 下的配置字典
        """
        self.config = config
        self.api_key = config.get("api_key", "")
        self.model = config.get("model", "")
        self.base_url = config.get("base_url", "")

    @abstractmethod
    def chat(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        """单轮/多轮对话

        Args:
            messages: OpenAI 格式的消息列表
                [{"role": "system", "content": "..."},
                 {"role": "user", "content": "..."}]
            temperature: 采样温度
            max_tokens: 最大生成 token 数

        Returns:
            LLMResponse
        """
        ...

    def chat_with_json(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> dict:
        """对话并解析为 JSON

        默认实现：调用 chat()，然后解析 JSON。
        子类可覆盖以使用原生 JSON mode。

        Args:
            messages: 消息列表
            temperature: 采样温度（JSON 模式建议低温度）
            max_tokens: 最大生成 token 数

        Returns:
            解析后的字典

        Raises:
            ValueError: 如果响应无法解析为 JSON
        """
        import json
        import re

        response = self.chat(messages, temperature=temperature, max_tokens=max_tokens)
        text = response.content.strip()

        # 尝试直接解析
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # 尝试提取 ```json ... ``` 代码块
        match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass

        # 尝试提取第一个 { ... } 块
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass

        raise ValueError(f"LLM 响应无法解析为 JSON:\n{text[:500]}")
