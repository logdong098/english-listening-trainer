# English Listening Trainer 🎧

基于新闻/播客素材的英语听力训练系统，通过 Telegram Bot 交互。

## 学习阶段

| 阶段 | 素材来源 | 目标 |
|------|---------|------|
| Stage 1 | VOA Learning English | 听清楚——慢速英语，抓词辨音 |
| Stage 2 | BBC Learning English | 听懂正常英语 |
| Stage 3 | CNN 10 | 适应自然语速 |
| Stage 4 | BBC News | 新闻英语 |
| Stage 5 | NPR / BBC Podcasts | 长篇听力 |
| Stage 6 | YouTube 原生内容 | 日常真实口语 |

## 处理流程

```
BBC / VOA 新闻 → 下载音频 → 获取/转录 Transcript
    → AI 分句 → 标记生词 → 标记语法 → 提取固定表达
    → 生成中文解释 → 生成 Shadowing 版本 → 生成复述题
```

## 学习者流程

```
🎧 听音频 → 📝 听写 → ✅ 对比 Transcript
    → 📚 今日 10 个表达 → 🗣 Shadowing → 🎤 复述
```

听写后自动 Diff 诊断：
- 🔇 漏听的词
- ❌ 听错的词
- 🔗 连读问题
- 📐 重点语法
- 🗣 口语替换建议

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置

编辑 `config/settings.yaml`：

```yaml
settings:
  current_stage: 1                    # 当前学习阶段 (1-6)
  llm:
    provider: "openai"                # LLM provider
    openai:
      api_key: "sk-your-key-here"
      model: "gpt-4o-mini"
  telegram:
    token: "YOUR_BOT_TOKEN"          # 从 @BotFather 获取
    allowed_users: []                # 空=不限制，或填 user ID
```

### 3. 获取素材

```bash
python run.py fetch
```

从当前阶段的素材源下载音频 + 字幕，LLM 处理生成课程包。

### 4. 启动 Bot

```bash
python run.py bot
```

在 Telegram 中打开你的 Bot，开始学习。

### 5. 测试

```bash
python run.py test-llm     # 测试 LLM 连通性
python run.py test-diff    # 测试听写 Diff 功能
python run.py status       # 查看状态
```

## Bot 命令

| 命令 | 功能 |
|------|------|
| `/start` | 开始 |
| `/today` | 获取今日素材（音频） |
| `/dictate` | 开始听写（直接发文本） |
| `/check` | 对比听写和 Transcript |
| `/transcript` | 查看标准 Transcript |
| `/expressions` | 今日 10 个表达 |
| `/shadowing` | 跟读版本 |
| `/quiz` | 复述题 |
| `/stage <1-6>` | 切换学习阶段 |
| `/stats` | 学习统计 |
| `/cancel` | 取消当前操作 |

## 架构

```
english-listening-trainer/
├── config/
│   ├── settings.yaml          # 全局配置 (LLM, Telegram, Whisper)
│   └── stages.yaml            # 6 个阶段的素材源配置
├── src/
│   ├── llm/                   # LLM 可替换模块
│   │   ├── base.py            # 抽象基类
│   │   ├── openai_provider.py # OpenAI 兼容 (GPT, 智谱, 通义, DeepSeek)
│   │   ├── anthropic_provider.py # Claude
│   │   ├── local_provider.py  # Ollama 本地
│   │   └── factory.py         # 工厂模式切换
│   ├── fetchers/              # 素材源获取
│   │   ├── base.py            # 抽象基类 + Material 数据类
│   │   ├── voa_fetcher.py     # VOA (RSS + 页面文本)
│   │   ├── bbc_fetcher.py    # BBC (RSS + 页面文本)
│   │   ├── youtube_fetcher.py # YouTube (yt-dlp + 字幕)
│   │   └── factory.py         # 工厂模式
│   ├── pipeline/              # 核心处理 Pipeline
│   │   ├── prompts.py          # LLM prompt 模板
│   │   ├── analyzer.py         # 分句 + 生词 + 语法 + 表达
│   │   ├── shadowing.py        # Shadowing 版本生成
│   │   ├── quiz.py             # 复述题生成
│   │   ├── diff_checker.py     # 听写 Diff 诊断
│   │   └── pipeline.py         # Pipeline 编排器
│   ├── storage/               # 存储
│   │   ├── database.py         # SQLite (课程/听写/进度)
│   │   └── file_manager.py     # 文件管理
│   └── bot/
│       └── telegram_bot.py    # Telegram Bot 交互
├── data/                      # 运行时数据 (git ignore)
│   ├── audio/                 # 音频文件
│   ├── transcripts/           # Transcript 文件
│   ├── lessons/               # 课程包 JSON
│   └── trainer.db             # SQLite 数据库
├── run.py                     # CLI 入口
├── requirements.txt           # Python 依赖
└── README.md
```

## LLM Provider 切换

所有 LLM 调用通过工厂模式，支持运行时切换：

```yaml
# config/settings.yaml
settings:
  llm:
    provider: "zhipu"           # 切换到智谱
    zhipu:
      api_key: "sk-xxx"
      model: "glm-4-flash"
      base_url: "https://open.bigmodel.cn/api/paas/v4"
```

支持的 Provider：
- `openai` - OpenAI GPT 系列
- `zhipu` - 智谱 GLM（OpenAI 兼容）
- `qwen` - 通义千问（OpenAI 兼容）
- `deepseek` - DeepSeek（OpenAI 兼容）
- `anthropic` - Anthropic Claude
- `local` - Ollama 本地模型

## Whisper 转录（后期扩展）

前期优先从素材源获取现成字幕（VOA/BBC 有完整文本，YouTube 有自动字幕）。
获取不到字幕时，启用 Whisper 本地转录：

```yaml
settings:
  whisper:
    enabled: true
    provider: "faster_whisper_local"
    faster_whisper_local:
      model_size: "base"
      device: "cuda"
      compute_type: "float16"
```

## License

MIT
