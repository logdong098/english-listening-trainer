"""OpenAI 兼容 LLM Provider

支持所有 OpenAI API 格式的服务：
- OpenAI 官方 (GPT-4o, GPT-4o-mini, ...)
- 智谱 GLM (通过 base_url 切换)
- 通义千问 (通过 base_url 切换)
- 本地 Ollama (通过 base_url 切换)
- 任何 OpenAI 兼容 API
"""

from __future__ import annotations

from typing import Any

from .base import BaseLLMProvider, LLMResponse


class OpenAIProvider(BaseLLMProvider):
    """OpenAI 兼容 LLM Provider"""

    def __init__(self, config: dict):
        super().__init__(config)
        self._client = None
        # Some OpenAI-compatible gateways do not implement response_format.
        self.json_mode = config.get("json_mode", True)

    def _get_client(self):
        """懒加载 OpenAI client"""
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError:
                raise ImportError(
                    "openai 库未安装。请运行: pip install openai"
                )
            self._client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url or None,
            )
        return self._client

    def chat(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        """调用 OpenAI Chat Completions API"""
        client = self._get_client()

        response = client.chat.completions.create(
            model=self.model,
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
        """调用 OpenAI API 并使用 JSON mode"""
        if not self.json_mode:
            return super().chat_with_json(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )

        client = self._get_client()

        response = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )

        import json

        content = response.choices[0].message.content or "{}"
        return json.loads(content)
