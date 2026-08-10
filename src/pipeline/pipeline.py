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
        import re
        safe_title = re.sub(r'[^\w\-]', '_', self.title)[:80] or "lesson"
        filepath = str(Path(lesson_dir) / f"{safe_title}.json")
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
        return filepath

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
                analysis = self._analyze_in_chunks(transcript)
            else:
                analysis = self.analyzer.analyze(transcript)
            lesson.analysis = analysis.to_dict()

            # 2. 生成 shadowing 版本
            try:
                shadowing = self.shadowing_gen.generate(transcript)
                lesson.shadowing = shadowing.to_dict()
            except Exception as e:
                print(f"  ⚠️ Shadowing 生成失败: {e}")
                from .shadowing import ShadowingResult
                lesson.shadowing = ShadowingResult(segments=[]).to_dict()

            # 3. 生成复述题
            try:
                quiz = self.quiz_gen.generate(transcript, quiz_count=quiz_count)
                lesson.quiz = quiz.to_dict()
            except Exception as e:
                print(f"  ⚠️ 复述题生成失败: {e}")
                from .quiz import QuizResult
                lesson.quiz = QuizResult(quizzes=[]).to_dict()

            lesson.status = "ready"

        except Exception as e:
            lesson.status = "failed"
            lesson.error = str(e)

        return lesson

    def _analyze_in_chunks(self, transcript: str, chunk_size: int = 800) -> AnalysisResult:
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
        for i, chunk in enumerate(chunks):
            print(f"  分析第 {i+1}/{len(chunks)} 段 ({len(chunk)} 字符)...")
            try:
                result = self.analyzer.analyze(chunk)
                for s in result.sentences:
                    s.id = len(all_sentences) + 1
                    all_sentences.append(s)
            except Exception as e:
                print(f"  ⚠️ 第 {i+1} 段分析失败: {e}")

        return AnalysisResult(sentences=all_sentences)
