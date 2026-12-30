"""Google News RSS plugin tool for OpenCall."""

from __future__ import annotations

import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

MAX_RSS_BYTES = 1_000_000


def parse_news_rss(xml_bytes: bytes, *, max_items: int = 5) -> str:
    """Parse RSS XML bytes into concise spoken headline lines."""
    root = ET.fromstring(xml_bytes)
    headlines: list[str] = []
    for item in root.findall("./channel/item")[:max_items]:
        title = (item.findtext("title") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        if title:
            headlines.append(f"{title} ({pub_date})" if pub_date else title)
    return "\n".join(headlines) or "I couldn't find any news on that."


def get_news(topic: str = "") -> str:
    """Fetch top Google News RSS headlines for today, or search by topic."""
    base = "https://news.google.com/rss"
    region = "hl=en-US&gl=US&ceid=US:en"
    cleaned = topic.strip()[:100]
    if cleaned.lower() in ("", "today", "news", "general", "top headlines"):
        url = f"{base}?{region}"
    else:
        query = urllib.parse.quote(f"{cleaned} when:1d")
        url = f"{base}/search?q={query}&{region}"

    request = urllib.request.Request(url, headers={"User-Agent": "OpenCall/0.1"})
    with urllib.request.urlopen(request, timeout=8) as response:
        xml_bytes = response.read(MAX_RSS_BYTES)
    return parse_news_rss(xml_bytes)
