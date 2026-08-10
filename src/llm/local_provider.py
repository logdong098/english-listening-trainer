"""本地 Ollama LLM Provider

用于本地运行开源模型（Llama 3, Qwen 等），无需 API Key。
需要本地安装 Ollama: https://ollama.com
"""

from __future__ import annotations

import json
import urllib.request
import urllib.error

from .base import BaseLLMProvider, LLMResponse


class LocalProvider(BaseLLMProvider):
    """Ollama 本地 LLM Provider"""

    def __init__(self, config: dict):
        super().__init__(config)
        self.base_url = config.get("base_url", "http://localhost:11434")

    def chat(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        """调用 Ollama Chat API"""
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json"}
        )

        try:
            with urllib.request.urlopen(req) as response:
                result = json.loads(response.read().decode("utf-8"))
                content = result.get("message", {}).get("content", "")
                return LLMResponse(content=content, raw=result)
        except urllib.error.URLError as e:
            raise ConnectionError(
                f"无法连接 Ollama ({self.base_url})。请确保 Ollama 正在运行。\n"
                f"安装: https://ollama.com\n"
                f"错误: {e}"
            )
