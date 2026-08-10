"""素材分析器——核心 LLM 处理模块

负责对 transcript 进行:
- 自动分句
- 标记生词
- 标记语法
- 提取固定表达
- 生成中文解释

一次 LLM 调用完成以上全部任务。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from src.llm.base import BaseLLMProvider
from .prompts import ANALYZE_TRANSCRIPT


@dataclass
class VocabularyItem:
    word: str
    pos: str
    meaning: str
    phonetic: str = ""


@dataclass
class GrammarPoint:
    pattern: str
    explanation: str
    example: str = ""


@dataclass
class Expression:
    phrase: str
    meaning: str
    usage: str = ""


@dataclass
class AnalyzedSentence:
    id: int
    text: str
    translation: str
    vocabulary: list[VocabularyItem] = field(default_factory=list)
    grammar_points: list[GrammarPoint] = field(default_factory=list)
    expressions: list[Expression] = field(default_factory=list)


@dataclass
class AnalysisResult:
    sentences: list[AnalyzedSentence] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "sentences": [
                {
                    "id": s.id,
                    "text": s.text,
                    "translation": s.translation,
                    "vocabulary": [vars(v) for v in s.vocabulary],
                    "grammar_points": [vars(g) for g in s.grammar_points],
                    "expressions": [vars(e) for e in s.expressions],
                }
                for s in self.sentences
            ]
        }

    def get_all_expressions(self, limit: int = 10) -> list[Expression]:
        """获取所有句子中的表达，去重后取前 N 个"""
        seen = set()
        result = []
        for s in self.sentences:
            for e in s.expressions:
                if e.phrase not in seen:
                    seen.add(e.phrase)
                    result.append(e)
                    if len(result) >= limit:
                        return result
        return result

    def get_all_vocabulary(self) -> list[VocabularyItem]:
        """获取所有生词"""
        seen = set()
        result = []
        for s in self.sentences:
            for v in s.vocabulary:
                if v.word not in seen:
                    seen.add(v.word)
                    result.append(v)
        return result


class TranscriptAnalyzer:
    """Transcript 分析器"""

    def __init__(self, llm: BaseLLMProvider):
        self.llm = llm

    def analyze(self, transcript: str) -> AnalysisResult:
        """分析 transcript

        一次 LLM 调用完成: 分句 + 生词 + 语法 + 表达 + 翻译

        Args:
            transcript: 英文 transcript 文本

        Returns:
            AnalysisResult
        """
        if not transcript or not transcript.strip():
            raise ValueError("Transcript 为空")

        prompt = ANALYZE_TRANSCRIPT.format(transcript=transcript)
        messages = [
            {"role": "system", "content": "You are an English learning content designer. Always respond in JSON."},
            {"role": "user", "content": prompt},
        ]

        result = self.llm.chat_with_json(messages, temperature=0.3, max_tokens=8192)
        return self._parse_result(result)

    def _parse_result(self, data: dict) -> AnalysisResult:
        """解析 LLM 返回的 JSON 为 AnalysisResult"""
        sentences = []
        for s_data in data.get("sentences", []):
            vocab = [
                VocabularyItem(
                    word=v.get("word", ""),
                    pos=v.get("pos", ""),
                    meaning=v.get("meaning", ""),
                    phonetic=v.get("phonetic", ""),
                )
                for v in s_data.get("vocabulary", [])
            ]
            grammar = [
                GrammarPoint(
                    pattern=g.get("pattern", ""),
                    explanation=g.get("explanation", ""),
                    example=g.get("example", ""),
                )
                for g in s_data.get("grammar_points", [])
            ]
            expressions = [
                Expression(
                    phrase=e.get("phrase", ""),
                    meaning=e.get("meaning", ""),
                    usage=e.get("usage", ""),
                )
                for e in s_data.get("expressions", [])
            ]
            sentences.append(AnalyzedSentence(
                id=s_data.get("id", len(sentences) + 1),
                text=s_data.get("text", ""),
                translation=s_data.get("translation", ""),
                vocabulary=vocab,
                grammar_points=grammar,
                expressions=expressions,
            ))

        return AnalysisResult(sentences=sentences)
