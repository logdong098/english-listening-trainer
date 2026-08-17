"""Pipeline 编排器

将各处理模块串联，完成从素材到学习课程的完整流程:

  Material (audio + transcript)
    → analyze (分句/生词/语法/表达/翻译)
    → shadowing (跟读版)
    → quiz (复述题)
    → Lesson (完整课程包)

一篇素材生成一个 Lesson，包含学习者需要的所有内容。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
import json

from src.llm.base import BaseLLMProvider
from src.fetchers.base import Material
from .analyzer import TranscriptAnalyzer, AnalysisResult
from .shadowing import ShadowingGenerator, ShadowingResult
from .quiz import QuizGenerator, QuizResult
from src.storage.file_manager import safe_stem


@dataclass
class Lesson:
    """一个完整的学习课程包"""
    # 素材信息
    title: str = ""
    source_url: str = ""
    audio_path: str = ""
    stage: int = 1
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    # 原始 transcript
    transcript: str = ""
    transcript_source: str = ""  # manual, auto, whisper

    # 处理结果
    analysis: Optional[dict] = None        # AnalysisResult.to_dict()
    shadowing: Optional[dict] = None       # ShadowingResult.to_dict()
    quiz: Optional[dict] = None            # QuizResult.to_dict()

    # 状态
    status: str = "pending"  # pending, processing, ready, failed
    error: str = ""

    def to_dict(self) -> dict:
        return vars(self)

    def save(self, lesson_dir: str) -> str:
        """保存课程包到文件

        Returns:
            保存的文件路径
        """
        Path(lesson_dir).mkdir(parents=True, exist_ok=True)
        # 文件名用标题（安全化）
        filepath = Path(lesson_dir) / f"{safe_stem(self.title, self.source_url)}.json"
        temporary_path = filepath.with_suffix(".json.tmp")
        with temporary_path.open("w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
        temporary_path.replace(filepath)
        return str(filepath)

    @classmethod
    def load(cls, filepath: str) -> "Lesson":
        """从文件加载课程包"""
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls(**data)


class Pipeline:
    """Pipeline 编排器"""

    def __init__(self, llm: BaseLLMProvider):
        self.llm = llm
        self.analyzer = TranscriptAnalyzer(llm)
        self.shadowing_gen = ShadowingGenerator(llm)
        self.quiz_gen = QuizGenerator(llm)

    def process(self, material: Material, quiz_count: int = 3) -> Lesson:
        """处理一条素材，生成完整课程包

        对于长文本，自动分段分析后合并结果。

        Args:
            material: 素材 (audio + transcript)
            quiz_count: 复述题数量

        Returns:
            Lesson
        """
        lesson = Lesson(
            title=material.title,
            source_url=material.source_url,
            audio_path=material.audio_path,
            stage=material.stage,
            transcript=material.transcript,
            transcript_source=material.transcript_source,
            status="processing",
        )

        partial_errors = []
        try:
            # 如果没有 transcript，标记为需要 Whisper
            if not material.transcript:
                lesson.status = "failed"
                lesson.error = "缺少 transcript，需要 Whisper 转录（暂未启用）"
                return lesson

            # 1. 分析 transcript (分句/生词/语法/表达/翻译)
            # 对于长文本，分段分析后合并
            transcript = material.transcript
            if len(transcript) > 1500:
                analysis, chunk_errors = self._analyze_in_chunks(transcript)
                partial_errors.extend(chunk_errors)
            else:
                analysis = self.analyzer.analyze(transcript)
            lesson.analysis = analysis.to_dict()

            # 2. Shadowing and quiz also use bounded chunks for long materials.
            shadowing, errors = self._generate_shadowing(transcript)
            lesson.shadowing = shadowing.to_dict()
            partial_errors.extend(errors)

            # 3. 生成复述题
            quiz, errors = self._generate_quiz(transcript, quiz_count)
            lesson.quiz = quiz.to_dict()
            partial_errors.extend(errors)

            lesson.status = "partial" if partial_errors else "ready"
            lesson.error = "; ".join(partial_errors)

        except Exception as e:
            lesson.status = "failed"
            lesson.error = str(e)

        return lesson

    def _split_for_generation(self, text: str, chunk_size: int = 5000) -> list[str]:
        """Split text on paragraph boundaries while keeping model input bounded."""
        paragraphs = [part.strip() for part in text.split("\n") if part.strip()]
        chunks: list[str] = []
        current = ""
        for paragraph in paragraphs or [text.strip()]:
            if len(paragraph) > chunk_size:
                if current:
                    chunks.append(current)
                    current = ""
                chunks.extend(
                    paragraph[offset:offset + chunk_size]
                    for offset in range(0, len(paragraph), chunk_size)
                )
                continue
            if current and len(current) + len(paragraph) + 1 > chunk_size:
                chunks.append(current)
                current = ""
            current = f"{current}\n{paragraph}".strip()
        if current:
            chunks.append(current)
        return chunks or [text[:chunk_size]]

    def _generate_shadowing(self, transcript: str) -> tuple[ShadowingResult, list[str]]:
        result = ShadowingResult(segments=[])
        errors = []
        for index, chunk in enumerate(self._split_for_generation(transcript), start=1):
            try:
                result.segments.extend(self.shadowing_gen.generate(chunk).segments)
            except Exception as exc:
                print(f"  ⚠️ Shadowing 第 {index} 段生成失败: {exc}")
                errors.append(f"shadowing chunk {index}: {exc}")
        if not result.segments and errors:
            errors.insert(0, "shadowing: no segments generated")
        return result, errors

    def _generate_quiz(self, transcript: str, quiz_count: int) -> tuple[QuizResult, list[str]]:
        if quiz_count <= 0:
            return QuizResult(quizzes=[]), []
        chunks = self._split_for_generation(transcript)
        if len(chunks) == 1:
            selected = [(chunks[0], quiz_count)]
        else:
            selected_chunks = chunks if len(chunks) <= quiz_count else [
                chunks[index * (len(chunks) - 1) // max(quiz_count - 1, 1)]
                for index in range(quiz_count)
            ]
            remaining = quiz_count
            selected = []
            for index, chunk in enumerate(selected_chunks):
                slots_left = len(selected_chunks) - index
                count = max(1, remaining - (slots_left - 1))
                selected.append((chunk, count))
                remaining -= count
        result = QuizResult(quizzes=[])
        errors = []
        for index, (chunk, count) in enumerate(selected, start=1):
            try:
                generated = self.quiz_gen.generate(chunk, quiz_count=count)
                result.quizzes.extend(generated.quizzes)
            except Exception as exc:
                print(f"  ⚠️ 复述题第 {index} 段生成失败: {exc}")
                errors.append(f"quiz chunk {index}: {exc}")
        for index, quiz in enumerate(result.quizzes, start=1):
            quiz.id = index
        if not result.quizzes and errors:
            errors.insert(0, "quiz: no quizzes generated")
        return result, errors

    def _analyze_in_chunks(self, transcript: str, chunk_size: int = 800) -> tuple[AnalysisResult, list[str]]:
        """分段分析长文本，然后合并结果"""
        # 按段落分割
        paragraphs = [p.strip() for p in transcript.split('\n') if p.strip()]
        
        # 合并段落直到接近 chunk_size，超长段落按句号切分
        chunks = []
        current_chunk = ""
        for para in paragraphs:
            # 如果单段就超过 chunk_size，按句号切分
            if len(para) > chunk_size:
                # 先把 current_chunk 存起来
                if current_chunk:
                    chunks.append(current_chunk)
                    current_chunk = ""
                # 按句号切分长段落
                sentences = para.split('. ')
                for sent in sentences:
                    sent = sent.strip() + ('.' if not sent.endswith('.') else '')
                    if len(current_chunk) + len(sent) > chunk_size and current_chunk:
                        chunks.append(current_chunk)
                        current_chunk = sent
                    else:
                        current_chunk = current_chunk + " " + sent if current_chunk else sent
            elif len(current_chunk) + len(para) > chunk_size and current_chunk:
                chunks.append(current_chunk)
                current_chunk = para
            else:
                current_chunk = current_chunk + "\n" + para if current_chunk else para
        if current_chunk:
            chunks.append(current_chunk)

        print(f"  📄 文本较长({len(transcript)}字符)，分 {len(chunks)} 段分析...")

        all_sentences = []
        errors = []
        for i, chunk in enumerate(chunks):
            print(f"  分析第 {i+1}/{len(chunks)} 段 ({len(chunk)} 字符)...")
            try:
                result = self.analyzer.analyze(chunk)
                for s in result.sentences:
                    s.id = len(all_sentences) + 1
                    all_sentences.append(s)
            except Exception as e:
                print(f"  ⚠️ 第 {i+1} 段分析失败: {e}")
                errors.append(f"analysis chunk {i + 1}: {e}")

        if not all_sentences and errors:
            raise RuntimeError("所有 transcript 分段分析均失败: " + "; ".join(errors))
        return AnalysisResult(sentences=all_sentences), errors
