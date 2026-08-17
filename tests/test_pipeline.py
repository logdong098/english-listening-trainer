"""Pipeline chunking and aggregation tests."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.pipeline.pipeline import Pipeline
from src.pipeline.quiz import QuizItem, QuizResult
from src.pipeline.shadowing import ShadowingResult, ShadowingSegment


class FakeShadowing:
    def generate(self, text):
        return ShadowingResult([ShadowingSegment(original=text[:10])])


class FakeQuiz:
    def generate(self, text, quiz_count=3):
        return QuizResult([
            QuizItem(id=index, type="retell", question=f"q-{index}")
            for index in range(1, quiz_count + 1)
        ])


def test_long_generation_is_chunked_and_ids_are_reassigned():
    pipeline = Pipeline(None)
    pipeline.shadowing_gen = FakeShadowing()
    pipeline.quiz_gen = FakeQuiz()
    text = "\n".join(["A paragraph about listening practice."] * 300)

    shadowing, shadow_errors = pipeline._generate_shadowing(text)
    quiz, quiz_errors = pipeline._generate_quiz(text, quiz_count=3)

    assert len(shadowing.segments) > 1
    assert shadow_errors == []
    assert [item.id for item in quiz.quizzes] == [1, 2, 3]
    assert quiz_errors == []


if __name__ == "__main__":
    test_long_generation_is_chunked_and_ids_are_reassigned()
    print("All pipeline tests passed")
