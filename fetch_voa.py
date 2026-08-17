"""获取 VOA Let's Learn English 素材

VOA Learning English 的 RSS 全是直播流，没有可下载的 MP3。
这个脚本直接从 VOA Let's Learn English Level 2 课程页面获取素材：
- 有 MP3 音频
- 有对话文本（慢速英语，适合初学者）
"""
import sys, os, re, time, requests
from pathlib import Path
from bs4 import BeautifulSoup

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import load_config, resolve_path
from src.fetchers.base import Material
from src.llm.factory import LLMFactory
from src.pipeline.pipeline import Pipeline
from src.storage.database import Database

CONFIG_PATH = PROJECT_ROOT / "config" / "settings.yaml"
SETTINGS = load_config(CONFIG_PATH)["settings"]
PROXY_CONFIG = SETTINGS.get("proxy", {})
PROXY = {
    "http": PROXY_CONFIG.get("http", ""),
    "https": PROXY_CONFIG.get("https", ""),
} if PROXY_CONFIG.get("enabled") else None

# VOA Let's Learn English Level 2 课程页面
VOA_LESSONS = [
    "https://learningenglish.voanews.com/a/lets-learn-english-level-2-lesson1/3960391.html",
    "https://learningenglish.voanews.com/a/lets-learn-english-level-2-lesson2/3964263.html",
    "https://learningenglish.voanews.com/a/lets-learn-english-level-2-lesson3/3967223.html",
]

def fetch_voa_lesson(url):
    """从 VOA 课程页面获取音频+文本"""
    resp = requests.get(url, proxies=PROXY, timeout=30, headers={'User-Agent': 'Mozilla/5.0'})
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, 'html.parser')

    # 提取 MP3
    mp3_urls = re.findall(r'https?://[^\s"<>]+\.mp3[^\s"<>]*', resp.text)
    audio_url = mp3_urls[0] if mp3_urls else ''
    if not audio_url:
        raise ValueError(f"No MP3 found: {url}")

    # 提取标题
    title_tag = soup.find('h1') or soup.find('title')
    title = title_tag.get_text(strip=True) if title_tag else "VOA Lesson"

    # 提取文本
    all_paras = [p.get_text(strip=True) for p in soup.find_all('p') if len(p.get_text(strip=True)) > 20]
    all_paras = [p for p in all_paras if 'No media source' not in p and 'Get your free' not in p]
    transcript = '\n'.join(all_paras)
    if len(transcript) < 100:
        raise ValueError(f"Text too short: {len(transcript)} chars")

    return title, audio_url, transcript


def main():
    # 选第一个课程
    url = VOA_LESSONS[0]
    print(f"📡 Fetching: {url}")

    title, audio_url, transcript = fetch_voa_lesson(url)
    print(f"✅ Title: {title}")
    print(f"✅ Audio: {audio_url[:80]}")
    print(f"✅ Text: {len(transcript)} chars")
    print(f"   Preview: {transcript[:150]}")

    # 下载音频（带重试）
    title_safe = re.sub(r'[^\w\-]', '_', title)[:80]
    audio_dir = resolve_path(CONFIG_PATH, SETTINGS["data"]["audio_dir"])
    audio_dir.mkdir(parents=True, exist_ok=True)
    audio_path = str(audio_dir / f"{title_safe}.mp3")
    print(f"\n⬇️  Downloading audio...")
    for attempt in range(3):
        try:
            audio_resp = requests.get(audio_url, proxies=PROXY, timeout=300, stream=True,
                                      headers={'User-Agent': 'Mozilla/5.0'})
            with open(audio_path, 'wb') as f:
                for chunk in audio_resp.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            break
        except Exception as e:
            print(f"  Retry {attempt+1}/3: {e}")
            if attempt < 2:
                time.sleep(5)
            else:
                print(f"  ⚠️ Audio download failed, continuing without audio")
                audio_path = ""
                break
    if audio_path and os.path.exists(audio_path):
        print(f"✅ Audio: {os.path.getsize(audio_path):,} bytes")

    # 处理
    material = Material(
        title=title,
        source_url=url,
        audio_path=audio_path,
        transcript=transcript,
        transcript_source="manual",
        stage=1,
    )

    llm = LLMFactory(config_path=str(CONFIG_PATH)).get_provider()
    pipeline = Pipeline(llm)

    print(f"\n🔄 Processing...")
    lesson = pipeline.process(material, quiz_count=3)

    # 保存
    lesson_path = lesson.save(str(resolve_path(CONFIG_PATH, SETTINGS["data"]["lesson_dir"])))
    print(f"✅ Lesson saved: {lesson_path}")

    db = Database(str(resolve_path(CONFIG_PATH, SETTINGS["database"]["path"])))
    db.set_setting('current_stage', '1')
    lesson_id = db.save_lesson(
        title=lesson.title,
        source_url=lesson.source_url,
        audio_path=lesson.audio_path,
        lesson_path=lesson_path,
        stage=1,
        transcript_source=lesson.transcript_source,
        status=lesson.status,
    )
    expressions = [
        expression
        for sentence in (lesson.analysis or {}).get("sentences", [])
        for expression in sentence.get("expressions", [])
    ]
    db.save_review_items(lesson_id, expressions)
    print(f"✅ DB saved (ID: {lesson_id}, stage=1)")

    # Summary
    sents = lesson.analysis.get('sentences', [])
    all_expr = []
    all_vocab = []
    for s in sents:
        all_expr.extend(s.get('expressions', []))
        all_vocab.extend(s.get('vocabulary', []))

    print(f"\n{'='*50}")
    print(f"📊 Result:")
    print(f"  Sentences: {len(sents)}")
    print(f"  Vocabulary: {len(all_vocab)}")
    print(f"  Expressions: {len(all_expr)}")
    print(f"  Shadowing: {len((lesson.shadowing or {}).get('segments', []))}")
    print(f"  Quiz: {len((lesson.quiz or {}).get('quizzes', []))}")
    print(f"\n✅ Done! Send /today in Telegram.")


if __name__ == "__main__":
    main()
