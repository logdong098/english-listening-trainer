"""听写 Diff Checker 测试

不依赖 LLM 的词级对齐测试。
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def test_word_level_diff():
    """测试词级 diff（不依赖 LLM）"""
    from src.pipeline.diff_checker import DiffChecker, DiffResult

    # 创建一个 mock LLM（不实际调用）
    class MockLLM:
        def chat_with_json(self, messages, temperature=0.3, max_tokens=4096):
            return {
                "missing_words": [],
                "wrong_words": [],
                "connected_speech_issues": [],
                "grammar_focus": [],
                "speaking_suggestions": [],
                "overall_feedback": "",
            }
        def chat(self, messages, temperature=0.7, max_tokens=4096):
            from src.llm.base import LLMResponse
            return LLMResponse(content="{}")

    checker = DiffChecker(MockLLM())

    correct = "The company is expected to release its earnings next week."
    learner = "The company is expected to release its messages next week."

    result = checker._word_level_diff(correct, learner)

    # 应该检测到 wrong_words
    assert len(result.wrong_words) > 0, f"Expected wrong_words, got: {result.wrong_words}"
    assert result.wrong_words[0].learner == "messages"
    assert result.wrong_words[0].correct == "earnings"

    print("✅ test_word_level_diff passed")


def test_missing_words():
    """测试漏听检测"""
    from src.pipeline.diff_checker import DiffChecker

    class MockLLM:
        def chat_with_json(self, messages, temperature=0.3, max_tokens=4096):
            return {"missing_words": [], "wrong_words": []}
        def chat(self, messages, temperature=0.7, max_tokens=4096):
            from src.llm.base import LLMResponse
            return LLMResponse(content="{}")

    checker = DiffChecker(MockLLM())

    correct = "The quick brown fox jumps over the lazy dog"
    learner = "The quick fox jumps the dog"

    result = checker._word_level_diff(correct, learner)

    # "brown", "over", "lazy" 应该被检测为漏听
    missing_words = [w.word for w in result.missing_words]
    assert "brown" in missing_words, f"Expected 'brown' in missing: {missing_words}"
    assert "over" in missing_words, f"Expected 'over' in missing: {missing_words}"
    assert "lazy" in missing_words, f"Expected 'lazy' in missing: {missing_words}"

    print("✅ test_missing_words passed")


def test_accuracy():
    """测试准确率计算"""
    from src.pipeline.diff_checker import DiffChecker

    class MockLLM:
        def chat_with_json(self, messages, temperature=0.3, max_tokens=4096):
            return {}
        def chat(self, messages, temperature=0.7, max_tokens=4096):
            from src.llm.base import LLMResponse
            return LLMResponse(content="{}")

    checker = DiffChecker(MockLLM())

    correct = "one two three four five"
    learner = "one two three four five"

    result = checker._word_level_diff(correct, learner)
    assert result.accuracy == 1.0, f"Expected 100%, got {result.accuracy}"

    learner2 = "one two three"
    result2 = checker._word_level_diff(correct, learner2)
    assert result2.accuracy < 1.0, f"Expected <100%, got {result2.accuracy}"
    assert result2.accuracy == 0.6, f"Expected 60%, got {result2.accuracy}"

    # Punctuation and extra learner words must not make an incomplete answer
    # look perfect or change the denominator.
    result3 = checker._word_level_diff("one two", "one two extra!")
    assert result3.accuracy == 1.0
    result4 = checker._word_level_diff("one two.", "one")
    assert result4.accuracy == 0.5

    print("✅ test_accuracy passed")


def test_report_generation():
    """测试报告生成"""
    from src.pipeline.diff_checker import DiffResult, MissingWord, WrongWord

    result = DiffResult(
        missing_words=[MissingWord(word="expected to", context="is expected to")],
        wrong_words=[WrongWord(learner="messages", correct="measures", possible_reason="发音相近")],
        overall_feedback="注意连读",
        correct_word_count=8,
        total_word_count=10,
        accuracy=0.8,
    )

    report = result.to_report()
    assert "expected to" in report
    assert "messages" in report
    assert "measures" in report
    assert "80.0%" in report

    print("✅ test_report_generation passed")


def test_to_dict():
    """测试序列化"""
    from src.pipeline.diff_checker import DiffResult, MissingWord

    result = DiffResult(
        missing_words=[MissingWord(word="test")],
        correct_word_count=5,
        total_word_count=10,
        accuracy=0.5,
    )

    d = result.to_dict()
    assert d["missing_words"][0]["word"] == "test"
    assert d["stats"]["accuracy"] == 0.5

    print("✅ test_to_dict passed")


if __name__ == "__main__":
    test_word_level_diff()
    test_missing_words()
    test_accuracy()
    test_report_generation()
    test_to_dict()
    print("\n🎉 全部测试通过!")
