"""Synthetic fixtures. No copied article, device IDs, or live CDN links."""

import httpx
import pytest

from social_reader.browser import BrowserUnavailable
from social_reader.config import Settings
from social_reader.extractors import toutiao, toutiao_article
from social_reader.fetcher import Fetcher
from social_reader.router import route
from social_reader.service import ReaderService

URL = "https://www.toutiao.com/article/1234567890123456789/"
OTHER = URL.replace("12345", "54321")
IMAGE = "https://p3-sign.toutiaoimg.com/graph.jpg"
SHELL = "<title>今日头条</title><meta name='description' content='页面摘要'><div>推荐</div>"
HTML = f"""
<title>测试 &gt; 图文 - 今日头条</title>
<meta property="og:url" content="{URL}">
<div class="article-meta"><span>2026-02-03 09:05</span><span>·</span><span><a>测试作者</a></span></div>
<article class="tt-article-content" hidden>隐藏副本</article>
<article class="syl-article-base tt-article-content">
<p>首段</p><span hidden>隐藏文字</span>
<img src="data:image/gif;base64,AA" data-src="{IMAGE}">
<table><tr><th><p>项目</p></th><th>甲</th><th>乙</th></tr>
<tr><td><p>差值</p></td><td></td><td><p>−3%</p></td></tr></table>
<img src="{IMAGE}"><img src="//p3-sign.toutiaoimg.com/other.png">
<img src="https://toutiaoimg.com.example.org/wrong.jpg"><img src="data:image/png;base64,AA">
<aside>推荐</aside><script>脚本</script><p>末段</p></article>
<div>评论区</div><img src="https://p3-sign.toutiaoimg.com/avatar.png">"""


def service(html=HTML, renderer=None, *, redirect=None):
    def handle(request):
        if request.url.path.startswith("/is/"):
            return httpx.Response(302, headers={"location": URL + "?from=share"})
        assert request.url.path == URL.split(".com")[1] and not request.url.query
        if redirect:
            return httpx.Response(302, headers={"location": redirect})
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})

    settings = Settings()
    fetcher = Fetcher(settings, transport=httpx.MockTransport(handle), resolver=lambda *_: ["93.184.216.34"])
    return ReaderService(settings, fetcher=fetcher, renderer=renderer, domestic_media_only=True)


def test_article_share_preserves_cells_images_and_identity():
    d = service().read_page("分享 " + URL + "?share_token=sample&from=app", include_media=True)
    assert d["ok"] and d["author"] == "测试作者" and d["title"] == "测试 > 图文"
    assert d["body_text"] == "首段\n项目 | 甲 | 乙\n差值 | | −3%\n末段"
    assert d["published_at"] == "2026-02-03T09:05:00+08:00"
    assert d["canonical_url"] == d["source_url"] == URL
    assert d["media"]["images"] == [IMAGE, "https://p3-sign.toutiaoimg.com/other.png"]
    assert "share_token" not in str(d) and "PLATFORM_PARSER_PENDING" not in str(d)
    assert "IMAGES_NOT_TRANSCRIBED" in str(d)


def test_mobile_and_shortlinks_keep_the_video_route_separate():
    for link in (URL.replace("www.", "m."), "https://m.toutiao.com/is/Example/"):
        d = service().read_page(link)
        assert d["canonical_url"] == URL and d["type"] == "article"
        assert d["media"]["image_count"] == 2 and IMAGE not in str(d)
    assert route(URL.replace("article", "video")).extractor is toutiao
    assert route(URL).extractor is toutiao_article
    assert route(URL.replace("www.", "other.")).pending
    assert route(URL.replace(".com/", ".com.example/")).extractor is not toutiao_article


def test_browser_uses_canonical_link_and_waits_for_article():
    class Renderer:
        def render(self, url, *, ready):
            assert url == URL and not ready(SHELL)
            assert ready(HTML)
            return HTML

    d = service(SHELL, Renderer()).read_page(URL + "?device=example")
    assert d["ok"] and "BROWSER_RENDERED" in str(d)
    assert d["body_text"].endswith("末段")


@pytest.mark.parametrize(("html", "code"), [
    (SHELL, "CONTENT_NOT_FOUND"),
    ("<title>人机验证</title>", "FETCH_BLOCKED"),
    ("<p>登录后查看</p>", "LOGIN_REQUIRED"),
    (HTML.replace(URL, OTHER), "PARSE_CHANGED"),
    (HTML.split("</table>")[0], "CONTENT_NOT_FOUND"),
    (HTML.replace("首段", "付费解锁全文"), "PREVIEW_ONLY"),
    (HTML.replace("tt-article-content", "recommendations"), "CONTENT_NOT_FOUND"),
])
def test_no_success_from_shell_wall_or_wrong_article(html, code):
    d = service(html).read_page(URL)
    assert not d["ok"] and d["error_code"] == code


def test_browser_unavailable_and_access_wall():
    class Missing:
        def render(self, url, *, ready):
            raise BrowserUnavailable("未安装 Chrome")

    assert service(SHELL, Missing()).read_page(URL)["error_code"] == "CONTENT_NOT_FOUND"
    assert service("<p>安全验证</p>", Missing()).read_page(URL)["error_code"] == "FETCH_BLOCKED"


def test_external_redirect_is_refused():
    assert service(redirect="https://example.org/").read_page(URL)["error_code"] == "INVALID_URL"


def test_wrong_article_after_redirect_and_empty_browser():
    class Empty:
        def render(self, url, *, ready):
            assert not ready(SHELL)
            return SHELL

    def handle(request):
        if request.url.path == URL.split(".com")[1]:
            return httpx.Response(302, headers={"location": OTHER})
        return httpx.Response(200, text=HTML, headers={"content-type": "text/html"})

    settings = Settings()
    fetcher = Fetcher(settings, transport=httpx.MockTransport(handle), resolver=lambda *_: ["93.184.216.34"])
    assert ReaderService(settings, fetcher=fetcher).read_page(URL)["error_code"] == "PARSE_CHANGED"
    assert service(SHELL, Empty()).read_page(URL)["error_code"] == "CONTENT_NOT_FOUND"
