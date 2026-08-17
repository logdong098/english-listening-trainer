"""听写 Diff 检查器

对比学习者的听写和标准 transcript，生成详细诊断报告。

两层诊断:
1. 词级对齐 (difflib) → 找出漏听/错听
2. LLM 诊断 → 连读/语法/口语建议
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

from src.llm.base import BaseLLMProvider
from .prompts import DIFF_DIAGNOSIS


@dataclass
class MissingWord:
    word: str
    context: str = ""  # 出现在哪句话中


@dataclass
class WrongWord:
    learner: str
    correct: str
    possible_reason: str = ""


@dataclass
class ConnectedSpeechIssue:
    phrase: str
    issue: str = ""


@dataclass
class GrammarFocus:
    pattern: str
    note: str = ""


@dataclass
class SpeakingSuggestion:
    original: str
    alternatives: list[str] = field(default_factory=list)


@dataclass
class DiffResult:
    """听写诊断结果"""
    missing_words: list[MissingWord] = field(default_factory=list)
    wrong_words: list[WrongWord] = field(default_factory=list)
    connected_speech_issues: list[ConnectedSpeechIssue] = field(default_factory=list)
    grammar_focus: list[GrammarFocus] = field(default_factory=list)
    speaking_suggestions: list[SpeakingSuggestion] = field(default_factory=list)
    overall_feedback: str = ""

    # 基础统计
    correct_word_count: int = 0
    total_word_count: int = 0
    accuracy: float = 0.0  # 准确率

    def to_dict(self) -> dict:
        return {
            "missing_words": [vars(w) for w in self.missing_words],
            "wrong_words": [vars(w) for w in self.wrong_words],
            "connected_speech_issues": [vars(c) for c in self.connected_speech_issues],
            "grammar_focus": [vars(g) for g in self.grammar_focus],
            "speaking_suggestions": [vars(s) for s in self.speaking_suggestions],
            "overall_feedback": self.overall_feedback,
            "stats": {
                "correct_word_count": self.correct_word_count,
                "total_word_count": self.total_word_count,
                "accuracy": round(self.accuracy, 2),
            },
        }

    def to_report(self) -> str:
        """生成可读的诊断报告（用于 Telegram 展示）"""
        lines = []
        lines.append("📋 听写诊断报告")
        lines.append("")

        # 统计
        if self.total_word_count > 0:
            lines.append(f"📊 准确率: {self.accuracy:.1%} ({self.correct_word_count}/{self.total_word_count})")
            lines.append("")

        # 漏听
        if self.missing_words:
            lines.append("🔇 你漏听了:")
            for w in self.missing_words:
                lines.append(f"  • {w.word}" + (f" _(上下文: {w.context})_" if w.context else ""))
            lines.append("")

        # 错听
        if self.wrong_words:
            lines.append("❌ 你听错了:")
            for w in self.wrong_words:
                line = f"  • {w.learner} → {w.correct}"
                if w.possible_reason:
                    line += f" _({w.possible_reason})_"
                lines.append(line)
            lines.append("")

        # 连读
        if self.connected_speech_issues:
            lines.append("🔗 连读问题:")
            for c in self.connected_speech_issues:
                lines.append(f"  • {c.phrase}: {c.issue}")
            lines.append("")

        # 语法
        if self.grammar_focus:
            lines.append("📐 重点语法:")
            for g in self.grammar_focus:
                lines.append(f"  • {g.pattern}: {g.note}")
            lines.append("")

        # 口语建议
        if self.speaking_suggestions:
            lines.append("🗣 口语替换建议:")
            for s in self.speaking_suggestions:
                lines.append(f"  • {s.original}")
                for alt in s.alternatives:
                    lines.append(f"    → {alt}")
            lines.append("")

        # 总体反馈
        if self.overall_feedback:
            lines.append(f"💬 {self.overall_feedback}")

        return "\n".join(lines)


class DiffChecker:
    """听写 Diff 检查器"""

    def __init__(self, llm: BaseLLMProvider):
        self.llm = llm

    def check(self, correct_text: str, learner_text: str) -> DiffResult:
        """对比听写和标准文本

        Args:
            correct_text: 标准 transcript
            learner_text: 学习者的听写

        Returns:
            DiffResult
        """
        if not correct_text.strip():
            raise ValueError("标准 transcript 为空")
        if not learner_text.strip():
            raise ValueError("听写文本为空")

        # 第一层: 词级对齐（快速找出漏听/错听）
        result = self._word_level_diff(correct_text, learner_text)

        # 第二层: LLM 深度诊断（连读/语法/口语建议）
        try:
            llm_result = self._llm_diagnosis(correct_text, learner_text)
        except Exception as exc:
            # The deterministic diff is still useful when the model is down.
            result.overall_feedback = f"LLM 深度诊断暂不可用，已返回基础对比结果：{exc}"
            return result

        # 合并结果
        result.connected_speech_issues = llm_result.connected_speech_issues
        result.grammar_focus = llm_result.grammar_focus
        result.speaking_suggestions = llm_result.speaking_suggestions
        result.overall_feedback = llm_result.overall_feedback

        # 补充 LLM 发现的漏听/错听
        existing_missing = {w.word.lower() for w in result.missing_words}
        for mw in llm_result.missing_words:
            if mw.word.lower() not in existing_missing:
                result.missing_words.append(mw)

        existing_wrong = {(w.learner.lower(), w.correct.lower()) for w in result.wrong_words}
        for ww in llm_result.wrong_words:
            key = (ww.learner.lower(), ww.correct.lower())
            if key not in existing_wrong:
                result.wrong_words.append(ww)

        return result

    def _tokenize(self, text: str) -> list[str]:
        """简单分词: 按空格和标点拆分，保留单词，转小写"""
        # 标点不应影响单词数；连字符和撇号保留为单词内部字符。
        return re.findall(r"[a-z]+(?:['-][a-z]+)*", text.lower())

    def _word_level_diff(self, correct_text: str, learner_text: str) -> DiffResult:
        """词级对齐 diff"""
        correct_words = self._tokenize(correct_text)
        learner_words = self._tokenize(learner_text)

        matcher = SequenceMatcher(None, correct_words, learner_words)

        result = DiffResult()
        result.total_word_count = len(correct_words)

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                result.correct_word_count += (i2 - i1)
            elif tag == "delete":
                # correct 有，learner 没有 → 漏听
                for i in range(i1, i2):
                    word = correct_words[i]
                    if word[0].isalpha():
                        context_start = max(0, i - 3)
                        context_end = min(len(correct_words), i + 4)
                        context = " ".join(correct_words[context_start:context_end])
                        result.missing_words.append(MissingWord(word=word, context=context))
            elif tag == "replace":
                # correct 和 learner 不同 → 错听
                for offset in range(max(i2 - i1, j2 - j1)):
                    correct_word = correct_words[i1 + offset] if i1 + offset < i2 else ""
                    learner_word = learner_words[j1 + offset] if j1 + offset < j2 else ""
                    if correct_word and learner_word:
                        result.wrong_words.append(WrongWord(
                            learner=learner_word,
                            correct=correct_word,
                        ))
                    elif correct_word:
                        result.missing_words.append(MissingWord(word=correct_word))

            # insert (learner 多写的) 暂不处理

        if result.total_word_count > 0:
            result.accuracy = result.correct_word_count / result.total_word_count

        return result

    def _llm_diagnosis(self, correct_text: str, learner_text: str) -> DiffResult:
        """LLM 深度诊断"""
        prompt = DIFF_DIAGNOSIS.format(
            correct_text=correct_text,
            learner_text=learner_text,
        )
        messages = [
            {"role": "system", "content": "You are an English listening diagnostician. Always respond in JSON."},
            {"role": "user", "content": prompt},
        ]

        data = self.llm.chat_with_json(messages, temperature=0.3)

        result = DiffResult()
        result.missing_words = [
            MissingWord(word=w, context="") for w in data.get("missing_words", [])
        ]
        result.wrong_words = [
            WrongWord(
                learner=w.get("learner", ""),
                correct=w.get("correct", ""),
                possible_reason=w.get("possible_reason", ""),
            )
            for w in data.get("wrong_words", [])
        ]
        result.connected_speech_issues = [
            ConnectedSpeechIssue(
                phrase=c.get("phrase", ""),
                issue=c.get("issue", ""),
            )
            for c in data.get("connected_speech_issues", [])
        ]
        result.grammar_focus = [
            GrammarFocus(
                pattern=g.get("pattern", ""),
                note=g.get("note", ""),
            )
            for g in data.get("grammar_focus", [])
        ]
        result.speaking_suggestions = [
            SpeakingSuggestion(
                original=s.get("original", ""),
                alternatives=s.get("alternatives", []),
            )
            for s in data.get("speaking_suggestions", [])
        ]
        result.overall_feedback = data.get("overall_feedback", "")

        return result
