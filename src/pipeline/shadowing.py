"""Shadowing 版本生成器

将文本拆分为适合跟读练习的片段，标注连读、重读、弱读。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from src.llm.base import BaseLLMProvider
from .prompts import SHADOWING


@dataclass
class ShadowingSegment:
    original: str
    chunks: list[str] = field(default_factory=list)
    linked: str = ""
    stress_notes: str = ""
    rhythm_notes: str = ""


@dataclass
class ShadowingResult:
    segments: list[ShadowingSegment] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "segments": [
                {
                    "original": seg.original,
                    "chunks": seg.chunks,
                    "linked": seg.linked,
                    "stress_notes": seg.stress_notes,
                    "rhythm_notes": seg.rhythm_notes,
                }
                for seg in self.segments
            ]
        }


class ShadowingGenerator:
    """Shadowing 版本生成器"""

    def __init__(self, llm: BaseLLMProvider):
        self.llm = llm

    def generate(self, text: str) -> ShadowingResult:
        """生成 Shadowing 版本

        Args:
            text: 英文文本

        Returns:
            ShadowingResult
        """
        if not text or not text.strip():
            raise ValueError("文本为空")

        prompt = SHADOWING.format(text=text)
        messages = [
            {"role": "system", "content": "You are an English pronunciation coach. Always respond in JSON."},
            {"role": "user", "content": prompt},
        ]

        result = self.llm.chat_with_json(messages, temperature=0.3)
        return self._parse_result(result)

    def _parse_result(self, data: dict) -> ShadowingResult:
        segments = []
        for seg_data in data.get("segments", []):
            segments.append(ShadowingSegment(
                original=seg_data.get("original", ""),
                chunks=seg_data.get("chunks", []),
                linked=seg_data.get("linked", ""),
                stress_notes=seg_data.get("stress_notes", ""),
                rhythm_notes=seg_data.get("rhythm_notes", ""),
            ))
        return ShadowingResult(segments=segments)
