"""fetch_url tool: link extraction, SSRF guard, HTML → text, chat wiring."""

from unittest.mock import patch

import pytest

from modules.chat import facade
from modules.search import fetch


def test_extract_urls_strips_punctuation_and_dedupes():
    text = (
        "глянь https://kwork.ru/user/x?_page=1, и ещё (https://example.com/a). "
        "https://kwork.ru/user/x?_page=1 https://third.ru https://fourth.ru"
    )
    assert fetch.extract_urls(text, limit=3) == [
        "https://kwork.ru/user/x?_page=1",
        "https://example.com/a",
        "https://third.ru",
    ]


def test_extract_urls_none():
    assert fetch.extract_urls("просто текст без ссылок") == []


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8002/admin",
        "http://127.0.0.1/",
        "http://10.0.0.5/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/",
        "ftp://example.com/file",
        "file:///etc/passwd",
    ],
)
def test_internal_and_non_http_addresses_are_refused(url):
    with pytest.raises(fetch.FetchError):
        fetch._check_url(url)


def test_html_to_text_drops_scripts_and_keeps_meta():
    html = (
        "<html><head><title>Профиль</title>"
        '<meta name="description" content="PHP/Laravel разработчик">'
        "<script>var secret=1</script><style>.a{}</style></head>"
        "<body><h1>Артем</h1><p>Навыки: Laravel</p><noscript>включите JS</noscript></body></html>"
    )
    title, desc, text = fetch._html_to_text(html)
    assert title == "Профиль"
    assert desc == "PHP/Laravel разработчик"
    assert "Артем" in text and "Laravel" in text
    assert "secret" not in text and "включите JS" not in text


def test_fetch_url_formats_result_and_truncates():
    html = "<html><head><title>T</title></head><body>" + "<p>слово</p>" * 2000 + "</body></html>"
    with (
        patch.object(fetch, "_http_get", return_value=("https://e.com/", "text/html", html)),
        patch.object(fetch, "PLAYWRIGHT_AVAILABLE", False),
    ):
        out = fetch.fetch_url("e.com", max_chars=500)
    assert out.startswith("URL: https://e.com/\nЗаголовок: T")
    assert out.endswith("…[текст обрезан]")


def test_fetch_url_renders_js_shell_in_browser():
    shell = "<html><head><title>Shell</title></head><body><div id=app></div></body></html>"
    with (
        patch.object(fetch, "_http_get", return_value=("https://spa.ru/", "text/html", shell)),
        patch.object(fetch, "PLAYWRIGHT_AVAILABLE", True),
        patch.object(fetch, "_render", return_value=("SPA", "отрендеренный профиль " * 10)),
    ):
        out = fetch.fetch_url("https://spa.ru/")
    assert "отрендеренный профиль" in out


def test_fetch_url_safe_never_raises():
    text, ok = fetch.fetch_url_safe("http://127.0.0.1:8002/")
    assert ok is False
    assert "внутренняя сеть" in text


def test_web_search_toggle_gives_both_tools():
    names = [t["function"]["name"] for t in facade._build_tools(False, True)]
    assert names == ["web_search", "fetch_url"]


def test_execute_fetch_url_tool():
    with patch("modules.search.fetch.fetch_url_safe", return_value=("URL: x\nтекст", True)) as m:
        result, found = facade._execute_tool_call("fetch_url", {"url": "https://x.ru"}, None, [])
    m.assert_called_once_with("https://x.ru")
    assert found and "текст" in result


def test_prefetch_opens_links_from_message():
    with patch("modules.search.fetch.fetch_url_safe", return_value=("URL: k\nпрофиль", True)):
        block, urls = facade._prefetch_web_context(
            "https://kwork.ru/user/x помоги улучшить профиль", use_tools=True
        )
    assert urls == ["https://kwork.ru/user/x"]
    assert "профиль" in block and "не говори" in block


def test_prefetch_without_links_searches_only_for_toolless_models():
    with patch(
        "modules.search.service.web_search_service.search", return_value="1. **R**"
    ) as search:
        assert facade._prefetch_web_context("курс доллара", use_tools=True) == ("", [])
        search.assert_not_called()
        block, _ = facade._prefetch_web_context("курс доллара", use_tools=False)
    assert "1. **R**" in block
