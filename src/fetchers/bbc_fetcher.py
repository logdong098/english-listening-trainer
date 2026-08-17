"""BBC Learning English Fetcher

从 BBC Learning English 获取素材。
- 通过 RSS feed 获取素材列表
- 下载音频 + 获取配套文本

BBC Learning English 页面结构:
- MP3 音频在页面源码中（downloads.bbc.co.uk 域名）
- 文本在 div.content-no-sidebar 等容器中
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from .base import BaseFetcher, Material
from src.storage.file_manager import safe_stem


class BBCFetcher(BaseFetcher):
    """BBC Learning English Fetcher"""

    def fetch_list(self, limit: int = 5) -> list[dict]:
        """通过 RSS feed 获取素材列表"""
        feed_url = self.config.get("feed", "")
        if not feed_url:
            raise ValueError("BBC fetcher 配置缺少 feed URL")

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
        """下载 BBC 音频和文本"""
        import requests
        from bs4 import BeautifulSoup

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

        # 3. 下载音频（带重试和流式下载）
        audio_path = ""
        if audio_url:
            Path(audio_dir).mkdir(parents=True, exist_ok=True)
            title_safe = safe_stem(item.get("title", "bbc_audio"), url)
            audio_path = str(Path(audio_dir) / f"{title_safe}.mp3")

            self._download_with_retry(audio_url, audio_path, proxies)

        # 4. 提取文本
        transcript = self._extract_transcript(soup)

        return Material(
            title=item.get("title", ""),
            source_url=url,
            audio_path=audio_path,
            transcript=transcript,
            transcript_source="manual",
            stage=self.stage,
            extra={"published": item.get("published", "")},
        )

    def _download_with_retry(self, url: str, path: str, proxies: dict = None,
                             max_retries: int = 3):
        """流式下载音频文件，带重试"""
        import requests
        import time

        for attempt in range(max_retries):
            try:
                resp = requests.get(
                    url,
                    proxies=proxies or None,
                    timeout=300,
                    stream=True,
                    headers={"User-Agent": "Mozilla/5.0"},
                )
                resp.raise_for_status()

                with open(path, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                return  # 成功
            except Exception as e:
                print(f"  下载重试 {attempt+1}/{max_retries}: {e}")
                if attempt < max_retries - 1:
                    time.sleep(3)
                else:
                    raise

    def _extract_transcript(self, soup) -> str:
        """从 BBC 页面提取文本"""
        # BBC 页面文本通常在多种容器中
        for selector in [
            {"class_": "content-no-sidebar"},
            {"class_": re.compile(r"text|article|body|content|main", re.I)},
        ]:
            div = soup.find("div", **selector) if isinstance(selector, dict) else None
            if div:
                paras = div.find_all("p")
                text = "\n".join(p.get_text(strip=True) for p in paras if len(p.get_text(strip=True)) > 10)
                if len(text) > 100:
                    return text

        # Fallback: find all paragraphs >20 chars
        all_paras = soup.find_all("p")
        good = [p.get_text(strip=True) for p in all_paras if len(p.get_text(strip=True)) > 20]
        text = "\n".join(good)
        return text if len(text) > 100 else ""

    def _extract_audio_url(self, soup, base_url: str) -> Optional[str]:
        """从页面提取音频 URL"""
        from urllib.parse import urljoin

        # 方式1: 搜索页面源码中的 MP3 URL (BBC 最可靠的方式)
        import re
        page_text = str(soup)
        mp3_urls = re.findall(r'https?://[^\s"\'<>]+\.mp3[^\s"\'<>]*', page_text)
        # 过滤掉 tracking/ad URLs
        for u in mp3_urls:
            if "downloads.bbc.co.uk" in u or "bbc.co.uk" in u:
                return u
        if mp3_urls:
            return mp3_urls[0]

        # 方式2: <audio> 标签
        audio_tag = soup.find("audio")
        if audio_tag:
            source = audio_tag.find("source")
            if source and source.get("src") and source["src"] != "about:blank":
                return urljoin(base_url, source["src"])
            if audio_tag.get("src") and audio_tag["src"] != "about:blank":
                return urljoin(base_url, audio_tag["src"])

        # 方式3: <a> 标签 .mp3 链接
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if href.endswith(".mp3") or ".mp3?" in href:
                return urljoin(base_url, href)

        return None
