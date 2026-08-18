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

## 学习闭环

```
校准阶段和目标 → 先听整体 → 分段听写 → Diff 反馈
    → 复习 5-10 个高价值表达 → Shadowing 跟读 → 脱稿复述
    → 到期复习 → 下一篇合适难度的材料
```

## 学习者流程

```
🎧 先听整体 → 📝 听写并检查 → 📚 复习表达
    → 🗣 Shadowing → 🎤 主动复述 → 🔁 间隔复习
```

听写后自动 Diff 诊断：
- 🔇 漏听的词
- ❌ 听错的词
- 🔗 连读问题
- 📐 重点语法
- 🗣 口语替换建议

## 快速开始

### Docker 部署（推荐）

Docker 镜像已包含 Python 依赖、`yt-dlp` 和音频转换所需的 `ffmpeg`。运行 Bot：

```bash
cp .env.example .env
# 编辑 .env，至少填写 OPENAI_API_KEY、TELEGRAM_BOT_TOKEN
docker compose build
docker compose up -d
docker compose logs -f trainer
```

运行状态检查：

```bash
docker compose exec trainer python run.py status
```

运行容器内的基础 Diff 测试：

```bash
docker compose run --rm trainer test-diff
```

`.env` 仅用于本地 Compose 运行时，不应提交到 Git；`.env.example` 可以提交并作为配置模板。

抓取并生成课程包是按需执行的一次性任务：

```bash
docker compose run --rm trainer fetch 1
```

课程、音频、SQLite 数据库都保存在 Docker volume `trainer-data` 中。Bot 容器重启不会丢失学习记录。停止服务：

```bash
docker compose down
```

不要使用 `docker compose down -v`，除非确认要删除全部课程和学习数据。

### 1. 安装依赖

```bash
pip install -r requirements.txt
# 开发和测试环境额外安装
pip install -r requirements-dev.txt
```

### 2. 配置

不要把 Token 或 API Key 写入仓库。复制配置后，通过环境变量注入凭证：

```bash
export OPENAI_API_KEY="..."
export TELEGRAM_BOT_TOKEN="..."
export TELEGRAM_ALLOWED_USERS="6010218360"
```

在 `config/settings.yaml` 中选择 provider，并把 `allowed_users` 配置为自己的 Telegram user ID。只有明确设置 `allow_all: true` 时才允许所有用户访问。

### 3. 获取素材

```bash
python run.py fetch 1   # stage 可省略，默认读取配置
```

从当前阶段的素材源下载音频和字幕，生成课程包，并把表达加入间隔复习队列。多个素材源会按配置顺序自动回退。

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
| `/today` | 获取今日素材（没有素材时会自动抓取并处理） |
| `/dictate` | 开始听写（直接发文本） |
| `/check` | 对比听写和 Transcript |
| `/transcript` | 查看标准 Transcript |
| `/expressions` | 今日 10 个表达 |
| `/review` | 查看或标记到期表达复习 |
| `/shadowing` | 跟读版本 |
| `/quiz` | 复述题 |
| `/stage <1-6>` | 切换学习阶段 |
| `/stats` | 学习统计 |
| `/cancel` | 取消当前操作 |

`/today` 会展示当天的完整路线；如果当前阶段还没有素材，Bot 会自动抓取并处理。建议按路线完成输入、输出、反馈和复习，不要只查看 Transcript。`python run.py fetch <阶段>` 仍可用于手动预抓取指定阶段的素材。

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
│   ├── learning/              # 日课路线和学习阶段逻辑
│   │   └── plan.py             # 输入→输出→反馈→复习任务
│   ├── storage/               # 存储
│   │   ├── database.py         # SQLite (课程/听写/进度/复习队列)
│   │   └── file_manager.py     # 文件管理
│   └── bot/
│       └── telegram_bot.py    # Telegram Bot 交互
├── data/                      # 运行时数据 (git ignore)
│   ├── audio/                 # 音频文件
│   ├── transcripts/           # Transcript 文件
│   ├── lessons/               # 课程包 JSON
│   └── trainer.db             # SQLite 数据库
├── run.py                     # CLI 入口
├── requirements.txt           # Python 运行时依赖
├── Dockerfile                 # 生产镜像
├── docker-compose.yml         # Bot 服务和持久化 volume
├── .env.example               # Docker 环境变量模板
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
      api_key: "${ZHIPU_API_KEY}"
      model: "glm-4-flash"
      base_url: "https://open.bigmodel.cn/api/paas/v4"
```

支持的 Provider：
- `openai` - OpenAI GPT 系列
- `zhipu` - 智谱 GLM（OpenAI 兼容）
- `qwen` - 通义千问（OpenAI 兼容）
- `deepseek` - DeepSeek（OpenAI 兼容）
- `custom` - 任意 OpenAI Chat Completions 兼容的第三方 API
- `anthropic` - Anthropic Claude
- `local` - Ollama 本地模型
- `hermes` - 复用 Hermes 内置的 Provider 凭据

### 接入第三方 OpenAI 兼容 API

在 `config/settings.yaml` 中选择 `custom`，并填写服务商提供的 API 地址和模型名：

```yaml
settings:
  llm:
    provider: "custom"
    custom:
      api_key: "${CUSTOM_LLM_API_KEY}"
      model: "your-model-name"
      base_url: "https://your-provider.example/v1"
      json_mode: true
```

然后在 `.env`（Docker Compose）或运行环境变量（本地 CLI）中设置密钥：

```bash
CUSTOM_LLM_API_KEY=your-api-key
```

`base_url` 必须指向支持 OpenAI `chat/completions` 协议的 API 根路径，通常以 `/v1` 结尾。
默认 `json_mode: true`，会请求服务端原生 JSON 输出。若第三方网关报 `response_format` 不支持，将其改为 `false`，项目会改用普通文本响应并解析其中的 JSON：

```yaml
custom:
  json_mode: false
```

本地直接运行时需先把 `.env` 注入当前 shell，例如 `set -a; source .env; set +a`；Docker Compose 会自动读取项目根目录的 `.env`。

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
