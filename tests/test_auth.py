from unittest.mock import patch

import pytest

from magazine_scraper.auth import USER_AGENT, http_session, request_timeout


def test_user_agent_is_not_headless() -> None:
    """A browser-like user agent; nothing that advertises automation."""
    assert "Headless" not in USER_AGENT


def test_user_agent_advertises_linux() -> None:
    """A Linux UA matches the container it runs in."""
    assert "Linux" in USER_AGENT


def test_http_session_impersonates_chrome(monkeypatch: pytest.MonkeyPatch) -> None:
    """Default session impersonates Chrome's fingerprint and sends the desktop UA."""
    monkeypatch.delenv("SCRAPER_IMPERSONATE", raising=False)
    with patch("magazine_scraper.auth.Session") as session_cls:
        with http_session() as session:
            assert session is session_cls.return_value

    assert session_cls.call_args.kwargs["impersonate"] == "chrome"
    session_cls.return_value.headers.__setitem__.assert_called_with("User-Agent", USER_AGENT)
    session_cls.return_value.close.assert_called_once()


def test_http_session_honors_impersonate_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """SCRAPER_IMPERSONATE pins a specific Chrome fingerprint."""
    monkeypatch.setenv("SCRAPER_IMPERSONATE", "chrome124")
    with patch("magazine_scraper.auth.Session") as session_cls:
        with http_session():
            pass

    assert session_cls.call_args.kwargs["impersonate"] == "chrome124"


def test_request_timeout_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCRAPER_TIMEOUT_SECONDS", raising=False)
    assert request_timeout() == 30


def test_request_timeout_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCRAPER_TIMEOUT_SECONDS", "90")
    assert request_timeout() == 90
