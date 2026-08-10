"""Anthropic Claude LLM Provider

支持 Claude 3.5 / 3.7 系列模型。
"""

from __future__ import annotations

from .base import BaseLLMProvider, LLMResponse


class AnthropicProvider(BaseLLMProvider):
    """Anthropic Claude Provider"""

    def __init__(self, config: dict):
        super().__init__(config)
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError:
                raise ImportError(
                    "anthropic 库未安装。请运行: pip install anthropic"
                )
            self._client = anthropic.Anthropic(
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
        """调用 Anthropic Messages API"""
        client = self._get_client()

        # 分离 system 消息（Anthropic API 要求 system 单独传）
        system_content = ""
        chat_messages = []
        for msg in messages:
            if msg["role"] == "system":
                system_content += msg["content"] + "\n"
            else:
                chat_messages.append(msg)

        response = client.messages.create(
            model=self.model,
            system=system_content.strip() or "You are a helpful assistant.",
            messages=chat_messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        content = response.content[0].text if response.content else ""
        return LLMResponse(content=content, raw=response)
