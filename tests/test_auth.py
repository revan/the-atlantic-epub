from unittest.mock import patch

import pytest

from magazine_scraper.auth import USER_AGENT, browser_context


def test_user_agent_is_not_headless() -> None:
    """Playwright's default HeadlessChrome user agent gets a 403 block page."""
    assert "Headless" not in USER_AGENT


def test_user_agent_advertises_linux() -> None:
    """A Linux UA matches the Docker runtime; a macOS UA read as inconsistent."""
    assert "Linux" in USER_AGENT


def test_browser_context_uses_new_headless_full_browser(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Default: new headless on the full browser (channel=chromium) with the desktop UA.

    The full browser shares the fingerprint Cloudflare accepts, unlike the old
    chrome-headless-shell, and needs no display.
    """
    monkeypatch.delenv("SCRAPER_HEADLESS", raising=False)
    with patch("magazine_scraper.auth.sync_playwright") as sp:
        pw = sp.return_value.start.return_value
        browser = pw.chromium.launch.return_value
        with browser_context() as ctx:
            assert ctx is browser.new_context.return_value

    kwargs = pw.chromium.launch.call_args.kwargs
    assert kwargs["headless"] is True
    assert kwargs["channel"] == "chromium"
    assert browser.new_context.call_args.kwargs["user_agent"] == USER_AGENT


def test_browser_context_hardens_chromium_launch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Container-hardening flags keep Chromium from wedging on a constrained host."""
    monkeypatch.delenv("SCRAPER_HEADLESS", raising=False)
    with patch("magazine_scraper.auth.sync_playwright") as sp:
        pw = sp.return_value.start.return_value
        with browser_context():
            pass

    args = pw.chromium.launch.call_args.kwargs["args"]
    assert "--no-sandbox" in args
    assert "--disable-dev-shm-usage" in args
    assert "--disable-gpu" in args


def test_browser_context_sets_default_timeouts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every operation is time-bounded so a stuck page fails instead of hanging."""
    monkeypatch.delenv("SCRAPER_HEADLESS", raising=False)
    monkeypatch.setenv("SCRAPER_TIMEOUT_SECONDS", "45")
    with patch("magazine_scraper.auth.sync_playwright") as sp:
        pw = sp.return_value.start.return_value
        context = pw.chromium.launch.return_value.new_context.return_value
        with browser_context():
            pass

    context.set_default_navigation_timeout.assert_called_once_with(45_000)
    context.set_default_timeout.assert_called_once_with(45_000)


def test_browser_context_can_run_headful(monkeypatch: pytest.MonkeyPatch) -> None:
    """SCRAPER_HEADLESS=0 runs headful (for a host with a real or Xvfb display)."""
    monkeypatch.setenv("SCRAPER_HEADLESS", "0")
    with patch("magazine_scraper.auth.sync_playwright") as sp:
        pw = sp.return_value.start.return_value
        with browser_context():
            pass

    assert pw.chromium.launch.call_args.kwargs["headless"] is False
