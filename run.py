"""入口文件——统一 CLI 入口

用法:
    python run.py fetch [stage]  # 获取今日素材并处理
    python run.py bot          # 启动 Telegram Bot
    python run.py test-llm     # 测试 LLM 连通性
    python run.py test-diff    # 测试听写 Diff 功能
    python run.py status       # 查看当前状态
"""

from __future__ import annotations

import sys
import os
from pathlib import Path

# 将项目根目录加入 Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "config" / "settings.yaml"


def cmd_fetch(stage_override: int | None = None, config_path: str | Path = CONFIG_PATH):
    """获取今日素材并处理"""
    from src.config import load_config, resolve_path
    from src.fetchers.factory import FetcherFactory
    from src.llm.factory import LLMFactory
    from src.pipeline.pipeline import Pipeline
    from src.storage.database import Database
    from src.storage.file_manager import FileManager

    config_path = Path(config_path).resolve()

    # 加载配置
    config = load_config(config_path)
    settings = config["settings"]

    db_path = resolve_path(config_path, settings["database"]["path"])
    db = Database(str(db_path))

    configured_stage = db.get_setting("current_stage", str(settings.get("current_stage", 1)))
    current_stage = int(stage_override or configured_stage)
    print(f"📍 当前阶段: Stage {current_stage}")

    # 初始化模块
    fetcher_factory = FetcherFactory(str(config_path))
    stage_config = fetcher_factory.get_stage_config(current_stage)
    llm = LLMFactory(str(config_path)).get_provider()
    pipeline = Pipeline(llm)
    FileManager(str(resolve_path(config_path, settings["data"]["data_dir"])))

    # 依次尝试配置中的来源，避免单个 RSS/频道失效导致当天无法抓取。
    sources = stage_config.get("sources", [])
    if not sources:
        print(f"⚠️ Stage {current_stage} 没有配置素材源")
        return

    fetcher = None
    items = []
    for source in sources:
        print(f"\n📡 正在从 {source.get('type', '')} 获取素材列表...")
        try:
            candidate_fetcher = fetcher_factory.get_fetcher(source, current_stage)
            items = candidate_fetcher.fetch_list(limit=1)
            if items:
                fetcher = candidate_fetcher
                break
        except Exception as exc:
            print(f"⚠️ 来源不可用，尝试下一个来源: {exc}")
    if not items:
        print("⚠️ 没有获取到素材")
        return

    item = items[0]
    print(f"✅ 获取到: {item.get('title', '')}")

    # 2. 下载素材
    print("\n⬇️  正在下载音频和字幕...")
    audio_dir = str(resolve_path(config_path, settings["data"]["audio_dir"]))
    material = fetcher.download(item, audio_dir)
    print(f"✅ 音频: {material.audio_path}")
    print(f"✅ 字幕: {material.transcript_source} ({len(material.transcript)} 字符)")

    # 3. 检查是否需要 Whisper
    if material.transcript_source == "whisper" and not material.transcript:
        if settings.get("whisper", {}).get("enabled", False):
            print("\n🎤 使用 Whisper 转录音频...")
            # TODO: Whisper 转录（后续实现）
            print("⚠️ Whisper 转录尚未实现")
            return
        else:
            print("⚠️ 该素材没有字幕，且 Whisper 未启用。跳过。")
            return

    # 4. Pipeline 处理
    print("\n🔄 正在处理 transcript...")
    quiz_count = settings.get("daily", {}).get("quiz_count", 3)
    lesson = pipeline.process(material, quiz_count=quiz_count)

    if lesson.status == "failed":
        print(f"❌ 处理失败: {lesson.error}")
        return

    # 5. 保存课程包
    lesson_dir = str(resolve_path(config_path, settings["data"]["lesson_dir"]))
    lesson_path = lesson.save(lesson_dir)
    print(f"✅ 课程包已保存: {lesson_path}")

    # 6. 保存到数据库
    lesson_id = db.save_lesson(
        title=lesson.title,
        source_url=lesson.source_url,
        audio_path=lesson.audio_path,
        lesson_path=lesson_path,
        stage=lesson.stage,
        transcript_source=lesson.transcript_source,
        status=lesson.status,
    )
    expressions = [
        expression
        for sentence in (lesson.analysis or {}).get("sentences", [])
        for expression in sentence.get("expressions", [])
    ]
    db.save_review_items(lesson_id, expressions)
    print(f"✅ 课程记录已保存 (ID: {lesson_id})")

    # 7. 输出摘要
    print(f"\n{'='*50}")
    print(f"📋 素材: {lesson.title}")
    print(f"📍 阶段: Stage {lesson.stage}")
    print(f"📝 句子数: {len(lesson.analysis.get('sentences', [])) if lesson.analysis else 0}")
    print(f"📚 表达数: {sum(len(s.get('expressions', [])) for s in (lesson.analysis or {}).get('sentences', []))}")
    print(f"🗣 Shadowing 片段: {len(lesson.shadowing.get('segments', [])) if lesson.shadowing else 0}")
    print(f"🎤 复述题: {len(lesson.quiz.get('quizzes', [])) if lesson.quiz else 0}")
    print(f"{'='*50}")
    print(f"\n启动 Bot 开始学习: python run.py bot")


def cmd_bot():
    """启动 Telegram Bot"""
    from src.bot.telegram_bot import EnglishTrainerBot
    bot = EnglishTrainerBot(str(CONFIG_PATH))
    bot.run()


def cmd_test_llm():
    """测试 LLM 连通性"""
    from src.llm.factory import LLMFactory

    factory = LLMFactory(str(CONFIG_PATH))
    providers = factory.list_providers()
    print(f"支持的 LLM providers: {providers}")

    try:
        llm = factory.get_provider()
        print(f"当前 provider: {llm.__class__.__name__}")
        print(f"Model: {llm.model}")
        print(f"Base URL: {llm.base_url}")
        print(f"\n测试调用中...")

        response = llm.chat([
            {"role": "system", "content": "You are a helpful assistant. Reply in JSON."},
            {"role": "user", "content": 'Say hello and return {"message": "hello"} in JSON.'},
        ], temperature=0.3)
        print(f"✅ LLM 响应: {response.content[:200]}")
    except Exception as e:
        print(f"❌ LLM 测试失败: {e}")


def cmd_test_diff():
    """测试听写 Diff 功能"""
    from src.llm.factory import LLMFactory
    from src.pipeline.diff_checker import DiffChecker

    correct = "The company is expected to release its earnings next week. " \
              "Analysts say the measures will include cost cuts and layoffs."

    learner = "The company is expected to release its messages next week. " \
              "Analysts say the measures will include cost cuts."

    print("=== 听写 Diff 测试 ===")
    print(f"标准文本: {correct}")
    print(f"听写文本: {learner}")
    print()

    try:
        llm = LLMFactory(str(CONFIG_PATH)).get_provider()
        checker = DiffChecker(llm)
        result = checker.check(correct, learner)
        print(result.to_report())
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()


def cmd_status():
    """查看当前状态"""
    from src.config import load_config, resolve_path
    from src.storage.database import Database

    settings = load_config(CONFIG_PATH)["settings"]

    db = Database(str(resolve_path(CONFIG_PATH, settings["database"]["path"])))
    current_stage = int(db.get_setting("current_stage", str(settings.get("current_stage", 1))))
    stats = db.get_stats()
    lessons = db.list_lessons(limit=5)

    print(f"📍 当前阶段: Stage {current_stage}")
    print(f"📚 已完成课程: {stats['total_lessons']}")
    print(f"📝 听写次数: {stats['total_dictations']}")
    print(f"🎯 平均准确率: {stats['avg_accuracy']:.1%}")
    print(f"\n最近课程:")
    for l in lessons:
        print(f"  [{l['id']}] Stage {l['stage']} - {l['title']} ({l['status']})")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        print("\n可用命令: fetch [stage], bot, test-llm, test-diff, status")
        return

    cmd = sys.argv[1]
    if cmd == "fetch":
        stage = int(sys.argv[2]) if len(sys.argv) > 2 else None
        cmd_fetch(stage)
    elif cmd == "bot":
        cmd_bot()
    elif cmd == "test-llm":
        cmd_test_llm()
    elif cmd == "test-diff":
        cmd_test_diff()
    elif cmd == "status":
        cmd_status()
    else:
        print(f"未知命令: {cmd}")
        print("可用命令: fetch [stage], bot, test-llm, test-diff, status")


if __name__ == "__main__":
    main()
