"""Hermes 内置 LLM Provider

直接复用 Hermes Agent 的凭证池和 LLM 客户端来调用模型，
无需手动配置 API Key。适合本地开发验证阶段。

用法:
    在 settings.yaml 中设置:
      llm:
        provider: "hermes"
"""

from __future__ import annotations

import sys
import os
from typing import Any

from .base import BaseLLMProvider, LLMResponse

# Hermes agent 路径
HERMES_AGENT_PATH = os.path.join(
    os.environ.get("LOCALAPPDATA", ""),
    "hermes",
    "hermes-agent",
)
HERMES_VENV_PATH = os.path.join(HERMES_AGENT_PATH, "venv", "Lib", "site-packages")


class HermesProvider(BaseLLMProvider):
    """Hermes 内置 LLM Provider

    通过 Hermes 的 resolve_provider_client 解析凭证并调用模型，
    复用当前 Hermes 配置的 LLM（如 glm-5.2）。
    """

    def __init__(self, config: dict):
        super().__init__(config)
        self._client = None
        self._model = None
        self._provider_name = config.get("provider_name", "custom:lx")
        self._model_name = config.get("model", "glm-5.2")

    def _ensure_paths(self):
        """确保 Hermes agent 路径在 sys.path 中"""
        if HERMES_AGENT_PATH not in sys.path:
            sys.path.insert(0, HERMES_AGENT_PATH)
        if HERMES_VENV_PATH not in sys.path:
            sys.path.insert(0, HERMES_VENV_PATH)

    def _get_client(self):
        """通过 Hermes resolve_provider_client 获取 LLM 客户端"""
        if self._client is None:
            self._ensure_paths()
            from agent.auxiliary_client import resolve_provider_client

            client, model = resolve_provider_client(
                provider=self._provider_name,
                model=self._model_name,
            )
            if client is None:
                raise RuntimeError(
                    f"Hermes 无法解析 provider '{self._provider_name}' / model '{self._model_name}'"
                )
            self._client = client
            self._model = model
        return self._client

    def chat(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        """调用 Hermes 解析的 LLM 客户端"""
        client = self._get_client()

        response = client.chat.completions.create(
            model=self._model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        content = response.choices[0].message.content or ""
        return LLMResponse(content=content, raw=response)

    def chat_with_json(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> dict:
        """调用 LLM 并解析为 JSON

        优先尝试 JSON mode，失败则回退到文本解析。
        """
        client = self._get_client()

        # 先尝试 JSON mode
        try:
            response = client.chat.completions.create(
                model=self._model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content or "{}"
            if content.strip():
                import json
                return json.loads(content)
        except Exception:
            pass  # JSON mode 不支持或返回空，回退到普通 chat

        # 回退: 使用普通 chat + 文本解析
        response = self.chat(messages, temperature=temperature, max_tokens=max_tokens)
        return self._parse_json_from_text(response.content)

    def _parse_json_from_text(self, text: str) -> dict:
        """从文本中提取 JSON"""
        import json
        import re

        text = text.strip()

        # 直接解析
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # 提取 ```json ... ``` 代码块
        match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass

        # 提取 { ... } 块
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass

        raise ValueError(f"LLM 响应无法解析为 JSON:\n{text[:500]}")
