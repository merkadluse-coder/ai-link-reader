"""Public Toutiao articles. Keep the article subtree, never the feed or comments."""

from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import urljoin, urlsplit

from ..browser import BrowserUnavailable, Renderer
from ..errors import ErrorCode, ReaderError
from ..fetcher import DESKTOP_UA, Fetcher, FetchResult
from ..models import Extraction, Media
from ..security import validate_url
from .common import CN_TZ, ReadOptions, clean_text, detect_wall
from .htmltext import Paragraph, _Collector, parse_html

VERSION = "toutiao-article-0.1.0"
HOSTS = ("www.toutiao.com", "m.toutiao.com", "toutiao.com")
_IMAGE_HOSTS = ("toutiaoimg.com", "pstatp.com", "byteimg.com")
_PATH = re.compile(r"/article/([0-9]{15,22})/?")
_META = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d(?::\d\d)?)\s*·\s*(.+)")


def article_id(url: str) -> str | None:
    parts = urlsplit(url)
    match = _PATH.fullmatch(parts.path)
    return match[1] if match and parts.hostname in HOSTS else None


def public_url(url: str) -> str:
    if not (work := article_id(url)):
        raise ReaderError(ErrorCode.UNSUPPORTED_PLATFORM, "请提供头条文章直链")
    return f"https://www.toutiao.com/article/{work}/"


class _Article(_Collector):
    """Retain row boundaries even for tables with a paragraph in each cell."""

    def __init__(self) -> None:
        super().__init__(lambda a: "tt-article-content" in a.get("class", "").split())
        self.cells: list[str] = []
        self.cell_start: int | None = None

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if self._region() == "article":
            if tag == "tr":
                self.cells = []
            elif tag in {"td", "th"}:
                self.cell_start = len(self.doc.paragraphs)

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if tag in {"td", "th"} and self.cell_start is not None:
            paragraphs = self.doc.paragraphs
            self.cells.append(" ".join(p.text for p in paragraphs[self.cell_start:] if p.region == "article"))
            del paragraphs[self.cell_start:]
            self.cell_start = None
        elif tag == "tr" and self.cells:
            self.doc.paragraphs.append(Paragraph(" | ".join(self.cells), "article", "tr"))
            self.cells = []


def _parse(html: str, url: str) -> Extraction | None:
    parser = _Article()
    parser.feed(html)
    parser.close()
    doc = parser.doc
    for ref in (doc.canonical, doc.meta("og:url")):
        if not ref:
            continue
        try:
            work = article_id(urljoin(url, ref))
        except ValueError:
            work = None
        if work != article_id(url):
            raise ReaderError(ErrorCode.PARSE_CHANGED, "头条页面文章 ID 与链接不一致")
    body = clean_text(doc.text("article"))
    if not body or parser.article_depth is not None:
        wall = detect_wall(doc.title + "\n" + doc.text(), has_password=doc.has_password_input)
        if wall:
            raise wall
        return None
    if wall := detect_wall(body, has_password=doc.has_password_input):
        raise wall
    if any(s in body for s in ("付费解锁全文", "购买后阅读全文", "登录后查看全文")):
        raise ReaderError(ErrorCode.PREVIEW_ONLY, "页面仅提供文章预览")
    title = clean_text((doc.title or doc.meta("og:title")).removesuffix(" - 今日头条"))
    if not title or title == "今日头条":
        return None
    byline = parse_html(html, article_container=lambda a: "article-meta" in a.get("class", "").split())
    author = doc.meta("author")
    published = None
    if match := _META.search(byline.text("article")):
        author = clean_text(match[2])
        try:
            published = datetime.fromisoformat(match[1]).replace(tzinfo=CN_TZ)
        except ValueError:
            pass
    images = []
    for raw in doc.article_images:
        try:
            image = validate_url(urljoin(url, raw), _IMAGE_HOSTS)
        except (ValueError, ReaderError):
            continue
        if image.scheme == "https" and image.port == 443 and image.url not in images:
            images.append(image.url)
    result = Extraction(
        platform="toutiao", type="article", title=title, body=body, author=author,
        published_at=published, media=Media(images=images), canonical_url=url,
        extractor_version=VERSION, confidence=0.95,
    )
    if images:
        result.warn("IMAGES_NOT_TRANSCRIBED", "正文保留图注，图片中的文字和数据需另行查看")
    return result


def read(
    url: str, fetcher: Fetcher, options: ReadOptions, *, renderer: Renderer | None = None,
) -> tuple[Extraction, FetchResult]:
    canonical = public_url(url)
    fetched = fetcher.fetch(canonical, user_agent=DESKTOP_UA, scope=HOSTS)
    if article_id(fetched.url) != article_id(canonical):
        raise ReaderError(ErrorCode.PARSE_CHANGED, "头条跳转目标与指定文章不一致")
    if fetched.truncated:
        raise ReaderError(ErrorCode.CONTENT_NOT_FOUND, "头条文章页面超过大小上限，未取得完整内容")
    article = _parse(fetched.text, canonical)
    if article:
        return article, fetched
    if renderer is None:
        raise ReaderError(ErrorCode.CONTENT_NOT_FOUND, "头条未返回静态正文，请安装 Playwright 和 Chrome 并启用浏览器渲染")

    def ready(html: str) -> bool:
        nonlocal article
        article = _parse(html, canonical)
        return article is not None

    try:
        rendered = renderer.render(canonical, ready=ready)
    except BrowserUnavailable as error:
        raise ReaderError(ErrorCode.CONTENT_NOT_FOUND, f"头条动态正文需要浏览器渲染，{error}") from None
    article = article or _parse(rendered, canonical)
    if not article:
        raise ReaderError(ErrorCode.CONTENT_NOT_FOUND, "头条渲染后未找到完整文章正文")
    article.warn("BROWSER_RENDERED", "已使用本机 Chrome 渲染头条文章")
    return article, fetched
