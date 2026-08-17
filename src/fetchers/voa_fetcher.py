"""VOA Learning English Fetcher

从 VOA Learning English 获取慢速英语素材。
- 通过 RSS feed 获取素材列表
- 下载音频 + 获取配套文本（VOA 提供完整文本）
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from .base import BaseFetcher, Material
from src.storage.file_manager import safe_stem


class VOAFetcher(BaseFetcher):
    """VOA Learning English Fetcher"""

    def fetch_list(self, limit: int = 5) -> list[dict]:
        """通过 RSS feed 获取素材列表"""
        feed_url = self.config.get("feed", "")
        if not feed_url:
            raise ValueError("VOA fetcher 配置缺少 feed URL")

        feed = self._fetch_feed(feed_url)
        items = []
        for entry in feed.entries[:limit]:
            items.append({
                "title": entry.get("title", ""),
                "url": entry.get("link", ""),
                "published": entry.get("published", ""),
                "summary": entry.get("summary", ""),
            })
        return items

    def download(self, item: dict, audio_dir: str) -> Material:
        """下载 VOA 音频和文本

        VOA 页面可能包含:
        - MP3 音频链接
        - 完整文章文本
        - HLS 直播流（跳过这类页面）
        """
        import requests
        from bs4 import BeautifulSoup
        from urllib.parse import urljoin

        url = item.get("url", "")
        if not url:
            raise ValueError("素材 item 缺少 url")

        proxies = self._build_proxy_args()

        # 1. 获取页面
        resp = requests.get(url, proxies=proxies or None, timeout=30,
                            headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # 2. 提取音频 URL
        audio_url = self._extract_audio_url(soup, url)
        transcript_source = "manual"

        if not audio_url or "m3u8" in (audio_url or ""):
            # 没有可下载音频，只有文本
            audio_url = ""
            audio_path = ""
        else:
            # 3. 下载音频
            Path(audio_dir).mkdir(parents=True, exist_ok=True)
            title_safe = safe_stem(item.get("title", "voa_audio"), url)
            audio_path = str(Path(audio_dir) / f"{title_safe}.mp3")

            audio_resp = requests.get(audio_url, proxies=proxies or None, timeout=120,
                                      headers={"User-Agent": "Mozilla/5.0"})
            audio_resp.raise_for_status()
            with open(audio_path, "wb") as f:
                f.write(audio_resp.content)

        # 4. 提取文本
        transcript = self._extract_transcript(soup)

        return Material(
            title=item.get("title", ""),
            source_url=url,
            audio_path=audio_path,
            transcript=transcript,
            transcript_source=transcript_source,
            stage=self.stage,
            extra={"published": item.get("published", "")},
        )

    def _extract_transcript(self, soup) -> str:
        """从 VOA 页面提取文本"""
        # VOA 文章正文可能在多个容器中
        for selector in [
            {"class_": "body"},
            {"class_": "content"},
            {"id": "article-content"},
        ]:
            div = soup.find("div", **selector) if isinstance(selector, dict) else None
            if div:
                paras = div.find_all("p")
                text = "\n".join(p.get_text(strip=True) for p in paras if p.get_text(strip=True))
                if len(text) > 100:
                    return text

        # Fallback: find all paragraphs
        all_paras = soup.find_all("p")
        good = [p.get_text(strip=True) for p in all_paras if len(p.get_text(strip=True)) > 20]
        text = "\n".join(good)
        return text if len(text) > 100 else ""

    def _extract_audio_url(self, soup, base_url: str) -> Optional[str]:
        """从页面提取音频 URL"""
        from urllib.parse import urljoin

        # 方式1: <audio> 标签
        audio_tag = soup.find("audio")
        if audio_tag:
            source = audio_tag.find("source")
            if source and source.get("src") and source["src"] != "about:blank":
                return urljoin(base_url, source["src"])
            if audio_tag.get("src") and audio_tag["src"] != "about:blank":
                return urljoin(base_url, audio_tag["src"])

        # 方式2: <a> 标签 .mp3 链接
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if href.endswith(".mp3") or ".mp3?" in href:
                return urljoin(base_url, href)

        # 方式3: 搜索页面源码中的 MP3 URL
        import re
        page_text = str(soup)
        mp3_urls = re.findall(r'https?://[^\s"\'<>]+\.mp3[^\s"\'<>]*', page_text)
        if mp3_urls:
            return mp3_urls[0]

        return None
