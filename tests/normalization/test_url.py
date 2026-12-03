import pytest

from app.normalization.url import normalize_url


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("example.com", "https://example.com"),
        ("  example.com  ", "https://example.com"),
        ("HTTP://EXAMPLE.COM", "http://example.com"),
        ("https://EXAMPLE.COM/", "https://example.com"),
        ("https://example.com///", "https://example.com"),
        ("http://example.com:80", "http://example.com"),
        ("https://example.com:443", "https://example.com"),
        ("https://example.com:8080", "https://example.com:8080"),
        (
            "https://example.com/page/#section",
            "https://example.com/page",
        ),
        (
            "https://example.com/page?name=value#section",
            "https://example.com/page?name=value",
        ),
        (
            "https://пример.рф",
            "https://xn--e1afmkfd.xn--p1ai",
        ),
        (
            "https://8.8.8.8",
            "https://8.8.8.8",
        ),
    ],
)
def test_normalize_valid_urls(url, expected):
    assert normalize_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "ftp://example.com",
        "javascript:alert(1)",
        "http:///example.com",
        "https://",
        "https://localhost",
        "http://localhost:8000",
        "https://sub.localhost",
        "http://127.0.0.1",
        "http://192.168.1.1",
        "http://10.0.0.1",
        "http://172.16.0.1",
        "http://0.0.0.0",
        "http://[::1]",
        "https://example.com:99999",
        "https://example.com:abc",
        "https://user:password@example.com",
        "https://exa mple.com",
        "https://127.1",
    ],
)
def test_reject_invalid_urls(url):
    with pytest.raises(ValueError):
        normalize_url(url)


def test_normalize_url_requires_string():
    with pytest.raises(ValueError):
        normalize_url(None)
