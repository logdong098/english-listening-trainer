"""复述题生成器

基于 transcript 生成不同难度的复述练习题。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from src.llm.base import BaseLLMProvider
from .prompts import QUIZ


@dataclass
class QuizItem:
    id: int
    type: str  # retell, summary, opinion
    question: str
    key_points: list[str] = field(default_factory=list)
    sample_answer: str = ""
    difficulty: str = "medium"


@dataclass
class QuizResult:
    quizzes: list[QuizItem] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "quizzes": [
                {
                    "id": q.id,
                    "type": q.type,
                    "question": q.question,
                    "key_points": q.key_points,
                    "sample_answer": q.sample_answer,
                    "difficulty": q.difficulty,
                }
                for q in self.quizzes
            ]
        }


class QuizGenerator:
    """复述题生成器"""

    def __init__(self, llm: BaseLLMProvider):
        self.llm = llm

    def generate(self, transcript: str, quiz_count: int = 3) -> QuizResult:
        """生成复述题

        Args:
            transcript: 英文 transcript
            quiz_count: 题目数量

        Returns:
            QuizResult
        """
        if not transcript or not transcript.strip():
            raise ValueError("Transcript 为空")

        prompt = QUIZ.format(transcript=transcript, quiz_count=quiz_count)
        messages = [
            {"role": "system", "content": "You are an English speaking practice designer. Always respond in JSON."},
            {"role": "user", "content": prompt},
        ]

        result = self.llm.chat_with_json(messages, temperature=0.5)
        return self._parse_result(result)

    def _parse_result(self, data: dict) -> QuizResult:
        quizzes = []
        for q_data in data.get("quizzes", []):
            quizzes.append(QuizItem(
                id=q_data.get("id", len(quizzes) + 1),
                type=q_data.get("type", "retell"),
                question=q_data.get("question", ""),
                key_points=q_data.get("key_points", []),
                sample_answer=q_data.get("sample_answer", ""),
                difficulty=q_data.get("difficulty", "medium"),
            ))
        return QuizResult(quizzes=quizzes)
