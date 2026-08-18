"""Telegram Bot 交互界面

学习者通过 Telegram 完成完整的学习流程:
  🎧 听音频 → 📝 听写 → ✅ 对比 Transcript → 📚 表达 → 🗣 Shadowing → 🎤 复述

命令:
  /start    - 开始
  /today    - 获取今日素材
  /stage    - 查看/切换学习阶段
  /audio    - 获取音频
  /transcript - 查看标准 transcript
  /expressions - 查看今日表达
  /shadowing - 查看跟读版本
  /quiz     - 复述题
  /stats    - 学习统计

听写流程:
  /dictate  - 开始听写（Bot 记录下一条消息为听写内容）
  /check    - 对比听写和 transcript
  /diff     - 查看诊断报告
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

from src.llm.factory import LLMFactory
from src.storage.database import Database
from src.storage.file_manager import FileManager
from src.pipeline.diff_checker import DiffChecker
from src.pipeline.pipeline import Pipeline, Lesson
from src.config import get_setting, load_config, resolve_path
from src.fetchers.factory import FetcherFactory
from src.learning.plan import build_daily_plan, next_task


class EnglishTrainerBot:
    """英语听力学习 Telegram Bot"""

    def __init__(self, config_path: str = "config/settings.yaml"):
        self.config_path = config_path
        self._config = None
        self._load_config()

        # 初始化各模块
        self.llm_factory = LLMFactory(config_path)
        self.fetcher_factory = FetcherFactory(config_path)
        db_path = resolve_path(config_path, self._get_setting("database.path", "data/trainer.db"))
        data_dir = resolve_path(config_path, self._get_setting("data.data_dir", "data"))
        self.db = Database(str(db_path))
        self.file_manager = FileManager(str(data_dir))

        # 用户状态: user_id → 当前状态
        # 状态: {"mode": "dictating", "lesson_id": 123}
        self._user_states: dict[int, dict] = {}
        # 抓取可能需要下载音频并调用 LLM，确保同一时间只启动一次。
        self._fetch_lock = asyncio.Lock()

        # LLM 实例（懒加载）
        self._llm = None
        self._diff_checker = None

    def _load_config(self):
        self._config = load_config(self.config_path)

    def _get_setting(self, path: str, default=None):
        """获取 settings 嵌套配置: database.path → settings.database.path"""
        return get_setting(self._config, path, default)

    @property
    def llm(self):
        if self._llm is None:
            self._llm = self.llm_factory.get_provider()
        return self._llm

    @property
    def diff_checker(self) -> DiffChecker:
        if self._diff_checker is None:
            self._diff_checker = DiffChecker(self.llm)
        return self._diff_checker

    # ============================================================
    # 权限检查
    # ============================================================

    def _is_allowed(self, user_id: int) -> bool:
        allowed = self._get_setting("telegram.allowed_users", [])
        if isinstance(allowed, str):
            allowed = [item.strip() for item in allowed.split(",") if item.strip()]
            allowed = {int(item) for item in allowed if item.isdigit()}
        if not allowed:
            return bool(self._get_setting("telegram.allow_all", False))
        return user_id in allowed

    def _get_stage_config(self, stage: int) -> dict:
        try:
            return self.fetcher_factory.get_stage_config(stage)
        except (FileNotFoundError, ValueError):
            return {}

    def _get_stage(self, user_id: int) -> int:
        default_stage = str(self._get_setting("current_stage", 1))
        return int(self.db.get_setting("current_stage", default_stage, user_id=user_id))

    def _seed_user_review_items(self, lesson: dict, user_id: int) -> None:
        """Create a private review queue from the shared lesson content."""
        lesson_path = lesson.get("lesson_path", "")
        if not lesson_path or not Path(lesson_path).exists():
            return
        try:
            lesson_obj = Lesson.load(lesson_path)
        except (OSError, TypeError, ValueError, KeyError):
            return
        expressions = [
            expression
            for sentence in (lesson_obj.analysis or {}).get("sentences", [])
            for expression in sentence.get("expressions", [])
        ]
        self.db.save_review_items(lesson["id"], expressions, user_id=user_id)

    async def _reply_chunks(self, update: Update, text: str):
        """发送消息，避免超过 Telegram 的 4096 字符限制。"""
        for offset in range(0, len(text), 4000):
            await update.message.reply_text(text[offset:offset + 4000])

    # ============================================================
    # 命令处理器
    # ============================================================

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            await update.message.reply_text("抱歉，你没有使用权限。")
            return

        keyboard = [
            ["🎧 今日素材", "📝 开始听写"],
            ["📚 今日表达", "🗣 Shadowing"],
            ["🎤 复述题", "📊 统计"],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

        stage = self._get_stage(user_id)
        await update.message.reply_text(
            f"👋 欢迎使用英语听力训练!\n\n"
            f"📍 当前阶段: Stage {stage}\n"
            f"点击下方按钮开始学习，或使用命令:\n\n"
            f"/today - 获取今日素材\n"
            f"/dictate - 开始听写\n"
            f"/expressions - 今日表达\n"
            f"/review - 到期复习\n"
            f"/shadowing - 跟读练习\n"
            f"/quiz - 复述题\n"
            f"/stats - 学习统计",
            reply_markup=reply_markup,
        )

    async def cmd_today(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """获取今日素材"""
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            return

        stage = self._get_stage(user_id)
        lesson = self.db.get_latest_lesson(stage)

        if not lesson:
            await update.message.reply_text("⏳ 今日还没有素材，正在自动抓取，请稍候……")
            async with self._fetch_lock:
                # 另一个用户可能已经在等待锁时完成了抓取。
                lesson = self.db.get_latest_lesson(stage)
                if not lesson:
                    try:
                        from run import cmd_fetch

                        await asyncio.to_thread(cmd_fetch, stage, self.config_path)
                    except Exception as exc:
                        # 详细错误已由 CLI 流程输出到容器日志，避免把内部信息暴露给用户。
                        print(f"⚠️ 自动抓取今日素材失败: {exc}")
                    lesson = self.db.get_latest_lesson(stage)

            if not lesson:
                await update.message.reply_text(
                    "❌ 今日素材自动抓取失败，请稍后重试 /today。"
                )
                return

        # 发送音频
        audio_path = lesson.get("audio_path", "")
        if audio_path and Path(audio_path).exists():
            with open(audio_path, "rb") as audio_file:
                await update.message.reply_audio(
                    audio=audio_file,
                    title=lesson.get("title", "Today's Material"),
                    caption=f"🎧 {lesson.get('title', '')}\n📍 Stage {lesson.get('stage', 1)}",
                )
        else:
            await update.message.reply_text(
                f"📋 今日素材\n"
                f"标题: {lesson.get('title', '')}\n"
                f"阶段: Stage {lesson.get('stage', 1)}\n"
                f"⚠️ 音频文件不存在: {audio_path}"
            )

        # 记录活动
        self.db.record_activity(lesson["id"], "listened", user_id=user_id)
        self._seed_user_review_items(lesson, user_id)

        stage_config = self._get_stage_config(stage)
        plan = build_daily_plan(self.db.get_today_activities(lesson["id"], user_id=user_id))
        plan_lines = [
            f"\n📅 今日路线（Stage {stage}）",
            f"目标：{stage_config.get('goal', '完成一次完整听力训练')}",
        ]
        for index, task in enumerate(plan, start=1):
            marker = "✅" if task["done"] else "⬜"
            plan_lines.append(f"{marker} {index}. {task['label']}：{task['instruction']}")
        upcoming = next_task(plan)
        if upcoming:
            plan_lines.append(f"\n➡️ 下一步：{upcoming['label']}")
        else:
            plan_lines.append("\n🎉 今日路线已完成，明天继续复习和输入。")
        await update.message.reply_text("\n".join(plan_lines))

        # 提示下一步
        await update.message.reply_text(
            "🎧 请仔细听音频，然后发送 /dictate 开始听写。\n"
            "听写完成后发送 /check 对比检查。"
        )

    async def cmd_dictate(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """开始听写模式"""
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            return

        stage = self._get_stage(user_id)
        lesson = self.db.get_latest_lesson(stage)

        if not lesson:
            await update.message.reply_text("⚠️ 没有可用的素材，请先 /today 获取素材。")
            return

        # 设置用户状态为听写模式
        self._user_states[user_id] = {
            "mode": "dictating",
            "lesson_id": lesson["id"],
        }

        await update.message.reply_text(
            "📝 **听写模式**\n\n"
            "请直接发送你听到的内容（英文）。\n"
            "完成后发送 /check 对比检查。\n"
            "取消听写发送 /cancel"
        )

    async def cmd_check(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """对比听写和标准 transcript"""
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            return

        state = self._user_states.get(user_id)
        if not state or state.get("mode") != "dictating":
            await update.message.reply_text("⚠️ 你还没有开始听写。请先发送 /dictate")
            return

        learner_text = state.get("dictation", "")
        if not learner_text:
            await update.message.reply_text("⚠️ 你还没有输入听写内容。请直接发送你听到的英文。")
            return

        lesson_id = state["lesson_id"]
        lesson = self.db.get_lesson(lesson_id)
        if not lesson:
            await update.message.reply_text("⚠️ 找不到课程记录。")
            return

        # 加载 transcript
        lesson_path = lesson.get("lesson_path", "")
        if not lesson_path or not Path(lesson_path).exists():
            await update.message.reply_text("⚠️ 课程文件不存在。")
            return

        from src.pipeline.pipeline import Lesson as LessonObj
        lesson_obj = LessonObj.load(lesson_path)
        correct_text = lesson_obj.transcript

        if not correct_text:
            await update.message.reply_text("⚠️ 没有 transcript 可用于对比。")
            return

        await update.message.reply_text("🔍 正在分析你的听写...")

        # 执行 diff 检查
        try:
            result = self.diff_checker.check(correct_text, learner_text)
        except Exception as exc:
            await update.message.reply_text(f"⚠️ 听写分析失败，请稍后重试：{exc}")
            return

        # 保存听写记录
        self.db.save_dictation(
            lesson_id=lesson_id,
            learner_text=learner_text,
            diff_result=result.to_dict(),
            accuracy=result.accuracy,
            user_id=user_id,
        )

        # 记录活动
        self.db.record_activity(lesson_id, "dictated", user_id=user_id)

        # 发送报告
        report = result.to_report()
        await self._reply_chunks(update, report)

        # 清除听写状态
        self._user_states[user_id] = {"mode": "idle", "lesson_id": lesson_id}

    async def cmd_transcript(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """查看标准 transcript"""
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            return

        stage = self._get_stage(user_id)
        lesson = self.db.get_latest_lesson(stage)

        if not lesson:
            await update.message.reply_text("⚠️ 没有可用的素材。")
            return

        lesson_path = lesson.get("lesson_path", "")
        if not lesson_path or not Path(lesson_path).exists():
            await update.message.reply_text("⚠️ 课程文件不存在。")
            return

        from src.pipeline.pipeline import Lesson as LessonObj
        lesson_obj = LessonObj.load(lesson_path)

        transcript = lesson_obj.transcript
        # Telegram 消息长度限制 4096
        if len(transcript) > 4000:
            await self._reply_chunks(update, transcript)
        else:
            await self._reply_chunks(update, f"✅ Transcript\n\n{transcript}")

    async def cmd_expressions(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """查看今日表达"""
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            return

        stage = self._get_stage(user_id)
        lesson = self.db.get_latest_lesson(stage)

        if not lesson:
            await update.message.reply_text("⚠️ 没有可用的素材。")
            return

        lesson_path = lesson.get("lesson_path", "")
        if not lesson_path or not Path(lesson_path).exists():
            await update.message.reply_text("⚠️ 课程文件不存在。")
            return

        from src.pipeline.pipeline import Lesson as LessonObj
        lesson_obj = LessonObj.load(lesson_path)
        self._seed_user_review_items(lesson, user_id)

        if not lesson_obj.analysis:
            await update.message.reply_text("⚠️ 没有分析结果。")
            return

        # 提取所有表达
        expressions_count = int(self._get_setting("daily.expressions_count", 10))
        lines = [f"📚 今日 {expressions_count} 个表达\n"]

        count = 0
        seen = set()
        for sent in lesson_obj.analysis.get("sentences", []):
            for exp in sent.get("expressions", []):
                phrase = exp.get("phrase", "")
                if phrase and phrase not in seen:
                    seen.add(phrase)
                    count += 1
                    lines.append(f"{count}. {phrase}")
                    lines.append(f"   💡 {exp.get('meaning', '')}")
                    if exp.get("usage"):
                        lines.append(f"   📝 {exp.get('usage', '')}")
                    lines.append("")
                    if count >= expressions_count:
                        break
            if count >= expressions_count:
                break

        if count == 0:
            lines.append("暂无表达数据。")

        await self._reply_chunks(update, "\n".join(lines))
        self.db.record_activity(lesson["id"], "reviewed", user_id=user_id)

    async def cmd_shadowing(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """查看跟读版本"""
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            return

        stage = self._get_stage(user_id)
        lesson = self.db.get_latest_lesson(stage)

        if not lesson:
            await update.message.reply_text("⚠️ 没有可用的素材。")
            return

        lesson_path = lesson.get("lesson_path", "")
        if not lesson_path or not Path(lesson_path).exists():
            await update.message.reply_text("⚠️ 课程文件不存在。")
            return

        from src.pipeline.pipeline import Lesson as LessonObj
        lesson_obj = LessonObj.load(lesson_path)

        if not lesson_obj.shadowing:
            await update.message.reply_text("⚠️ 没有跟读数据。")
            return

        lines = ["🗣 Shadowing 跟读练习\n"]
        for seg in lesson_obj.shadowing.get("segments", []):
            lines.append(seg.get("original", ""))
            lines.append(f"🔹 {seg.get('linked', '')}")
            if seg.get("stress_notes"):
                lines.append(f"   💪 {seg['stress_notes']}")
            if seg.get("rhythm_notes"):
                lines.append(f"   🎵 {seg['rhythm_notes']}")
            lines.append("")

        # 分段发送（避免超长）
        text = "\n".join(lines)
        await self._reply_chunks(update, text)

        self.db.record_activity(lesson["id"], "shadowed", user_id=user_id)

    async def cmd_quiz(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """复述题"""
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            return

        stage = self._get_stage(user_id)
        lesson = self.db.get_latest_lesson(stage)

        if not lesson:
            await update.message.reply_text("⚠️ 没有可用的素材。")
            return

        lesson_path = lesson.get("lesson_path", "")
        if not lesson_path or not Path(lesson_path).exists():
            await update.message.reply_text("⚠️ 课程文件不存在。")
            return

        from src.pipeline.pipeline import Lesson as LessonObj
        lesson_obj = LessonObj.load(lesson_path)

        if not lesson_obj.quiz:
            await update.message.reply_text("⚠️ 没有复述题。")
            return

        lines = ["🎤 复述练习\n"]
        for q in lesson_obj.quiz.get("quizzes", []):
            diff_icon = {"easy": "🟢", "medium": "🟡", "hard": "🔴"}.get(q.get("difficulty", ""), "⚪")
            lines.append(f"{diff_icon} 题 {q.get('id', '')} ({q.get('difficulty', '')})")
            lines.append(f"❓ {q.get('question', '')}")
            lines.append(f"📌 要点: {', '.join(q.get('key_points', []))}")
            lines.append(f"✅ 参考答案: {q.get('sample_answer', '')}")
            lines.append("")

        await self._reply_chunks(update, "\n".join(lines))
        self.db.record_activity(lesson["id"], "retold", user_id=user_id)

    async def cmd_review(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """查看并标记到期表达复习。"""
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            return

        if context.args:
            try:
                item_id = int(context.args[0])
                remembered = len(context.args) < 2 or context.args[1].lower() in {"1", "y", "yes", "记得"}
            except ValueError:
                await update.message.reply_text("用法: /review 或 /review <编号> <1|0>")
                return
            if not self.db.review_item(item_id, remembered, user_id=user_id):
                await update.message.reply_text("⚠️ 找不到这个复习项。")
                return
            result = "记得" if remembered else "没记住"
            await update.message.reply_text(f"✅ 已记录：{result}。下次会按间隔自动安排复习。")
            return

        items = self.db.get_due_review_items(limit=10, user_id=user_id)
        if not items:
            await update.message.reply_text("🎉 今天没有到期的表达复习。")
            return

        lines = ["🔁 到期复习（记得请输入 /review 编号 1，不记得请输入 0）\n"]
        for item in items:
            lines.append(f"[{item['id']}] {item['phrase']}")
            lines.append(f"  含义：{item['meaning']}")
            if item["usage"]:
                lines.append(f"  用法：{item['usage']}")
            lines.append("")
        await self._reply_chunks(update, "\n".join(lines))

    async def cmd_stage(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """查看/切换学习阶段"""
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            return

        current = self._get_stage(user_id)

        if context.args:
            try:
                new_stage = int(context.args[0])
                if 1 <= new_stage <= 6:
                    self.db.set_setting("current_stage", str(new_stage), user_id=user_id)
                    await update.message.reply_text(f"✅ 已切换到 Stage {new_stage}")
                    return
                else:
                    await update.message.reply_text("⚠️ 阶段范围 1-6")
                    return
            except ValueError:
                await update.message.reply_text("用法: /stage 3 (1-6)")
                return

        stage_config = self._get_stage_config(current)
        await update.message.reply_text(
            f"📍 当前阶段: Stage {current}\n"
            f"📋 {stage_config.get('name', '')}\n"
            f"🎯 {stage_config.get('goal', '')}\n\n"
            f"切换阶段: /stage <1-6>，然后运行 python run.py fetch <阶段>"
        )

    async def cmd_stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """学习统计"""
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            return

        stats = self.db.get_stats(user_id=user_id)
        stage = self._get_stage(user_id)

        await update.message.reply_text(
            f"📊 学习统计\n\n"
            f"📍 当前阶段: Stage {stage}\n"
            f"📚 已完成课程: {stats['total_lessons']}\n"
            f"📝 听写次数: {stats['total_dictations']}\n"
            f"🎯 平均准确率: {stats['avg_accuracy']:.1%}"
        )

    async def cmd_cancel(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """取消当前操作"""
        user_id = update.effective_user.id
        if user_id in self._user_states:
            self._user_states[user_id] = {"mode": "idle"}
        await update.message.reply_text("已取消。")

    # ============================================================
    # 文本消息处理（听写输入）
    # ============================================================

    async def handle_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """处理文本消息——在听写模式下记录听写内容"""
        user_id = update.effective_user.id
        if not self._is_allowed(user_id):
            return

        button_handlers = {
            "🎧 今日素材": self.cmd_today,
            "📝 开始听写": self.cmd_dictate,
            "📚 今日表达": self.cmd_expressions,
            "🗣 Shadowing": self.cmd_shadowing,
            "🎤 复述题": self.cmd_quiz,
            "📊 统计": self.cmd_stats,
        }
        if update.message.text in button_handlers:
            await button_handlers[update.message.text](update, context)
            return

        state = self._user_states.get(user_id)
        if state and state.get("mode") == "dictating":
            # 累积听写内容
            existing = state.get("dictation", "")
            new_text = update.message.text
            if len(existing) + len(new_text) + 1 > 12000:
                await update.message.reply_text("⚠️ 听写内容已达到 12000 字符上限，请发送 /check 完成检查。")
                return
            if existing:
                state["dictation"] = existing + " " + new_text
            else:
                state["dictation"] = new_text
            self._user_states[user_id] = state

            await update.message.reply_text(
                "✅ 已记录。继续输入或发送 /check 对比检查。"
            )
        else:
            await update.message.reply_text(
                "请使用 /today 获取今日素材，或 /dictate 开始听写。"
            )

    # ============================================================
    # 启动
    # ============================================================

    def run(self):
        """启动 Bot"""
        token = self._get_setting("telegram.token", "")
        if not token or token == "YOUR_BOT_TOKEN":
            raise ValueError(
                "请先在 config/settings.yaml 中配置 telegram.token"
            )

        builder = Application.builder().token(token)

        # 代理配置（国内连接 Telegram 需要 SOCKS5 代理）
        proxy_url = self._get_setting("telegram.proxy", "")
        if proxy_url:
            # python-telegram-bot v20+ 使用 httpx 代理
            # 直接传 proxy URL 字符串给 builder
            builder = builder.proxy(proxy_url).get_updates_proxy(proxy_url)

        app = builder.build()

        # 注册命令
        app.add_handler(CommandHandler("start", self.cmd_start))
        app.add_handler(CommandHandler("today", self.cmd_today))
        app.add_handler(CommandHandler("dictate", self.cmd_dictate))
        app.add_handler(CommandHandler("check", self.cmd_check))
        app.add_handler(CommandHandler("transcript", self.cmd_transcript))
        app.add_handler(CommandHandler("expressions", self.cmd_expressions))
        app.add_handler(CommandHandler("review", self.cmd_review))
        app.add_handler(CommandHandler("shadowing", self.cmd_shadowing))
        app.add_handler(CommandHandler("quiz", self.cmd_quiz))
        app.add_handler(CommandHandler("stage", self.cmd_stage))
        app.add_handler(CommandHandler("stats", self.cmd_stats))
        app.add_handler(CommandHandler("cancel", self.cmd_cancel))

        # 文本消息处理（听写输入）
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_text))

        print("🤖 English Listening Trainer Bot 已启动...")
        app.run_polling()
