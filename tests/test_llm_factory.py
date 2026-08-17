"""LLM provider selection and JSON compatibility tests."""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.llm.base import LLMResponse
from src.llm.factory import LLMFactory
from src.llm.openai_provider import OpenAIProvider


def test_custom_provider_uses_its_own_config():
    config = """\
settings:
  llm:
    provider: custom
    custom:
      api_key: ${CUSTOM_LLM_API_KEY}
      model: vendor-model
      base_url: https://api.vendor.example/v1
      json_mode: false
"""
    previous_key = os.environ.get("CUSTOM_LLM_API_KEY")
    os.environ["CUSTOM_LLM_API_KEY"] = "test-custom-key"

    try:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.yaml"
            path.write_text(config, encoding="utf-8")
            provider = LLMFactory(str(path)).get_provider()

        assert isinstance(provider, OpenAIProvider)
        assert provider.api_key == "test-custom-key"
        assert provider.model == "vendor-model"
        assert provider.base_url == "https://api.vendor.example/v1"
        assert provider.json_mode is False
    finally:
        if previous_key is None:
            os.environ.pop("CUSTOM_LLM_API_KEY", None)
        else:
            os.environ["CUSTOM_LLM_API_KEY"] = previous_key


def test_json_mode_false_uses_generic_json_parser():
    class TextJsonProvider(OpenAIProvider):
        def chat(self, messages, temperature=0.7, max_tokens=4096):
            return LLMResponse(content='{"result": "ok"}')

    provider = TextJsonProvider({"json_mode": False})
    result = provider.chat_with_json([{"role": "user", "content": "test"}])

    assert result == {"result": "ok"}


if __name__ == "__main__":
    test_custom_provider_uses_its_own_config()
    test_json_mode_false_uses_generic_json_parser()
    print("All LLM factory tests passed")
