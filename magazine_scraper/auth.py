"""Browser context used for scraping.

There is deliberately no login here.  Two facts make one unnecessary and
one impossible:

* The Atlantic's paywall is a *client-side* metered overlay — full article
  HTML is server-rendered on every request, and ``scrape_article`` reads the
  raw DOM with BeautifulSoup, so the overlay never applies.  An anonymous
  context returns complete articles.
* The sign-in form is protected by reCAPTCHA, which rejects the submission
  with ``invalid_recaptcha`` under headless *and* headed Playwright.  A
  credential flow cannot be made to work from automation.
"""

import os
from collections.abc import Generator
from contextlib import contextmanager

from playwright.sync_api import BrowserContext, sync_playwright

# The site serves a 403 "access has been blocked" page to Playwright's default
# HeadlessChrome user agent, so present as desktop Chrome instead.  The platform
# token must match the host the container actually runs on: Cloudflare flags a
# macOS user agent coming from our Linux containers as inconsistent and issues a
# challenge, so advertise Linux to match the Docker runtime.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
)

# Chromium flags for running reliably inside a container.  Without these,
# Chromium can wedge or crash on a constrained host (e.g. a NAS): the setuid
# sandbox cannot initialise as root, the default /dev/shm is too small for its
# shared-memory use, and there is no real GPU behind Xvfb.  Each symptom shows
# up as a hung page load rather than a clean error.
LAUNCH_ARGS = [
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
]


def _headless() -> bool:
    """Whether to launch Chromium headless.

    Default is headless, using the *new* headless mode together with
    ``channel="chromium"`` below.  That runs the full browser (not the old
    ``chrome-headless-shell``), so it shares the full browser's TLS/HTTP2
    fingerprint — the thing Cloudflare actually accepts — while needing no
    display, so it runs where headful cannot (e.g. a NAS whose Chromium wedges
    creating a window).  Set ``SCRAPER_HEADLESS=0`` to run headful, which needs
    a real or virtual (Xvfb) display.
    """
    return os.environ.get("SCRAPER_HEADLESS", "1") != "0"


def _timeout_ms() -> int:
    """Default timeout for every browser operation, in milliseconds.

    Bounds navigation and actions so a wedged page fails the job (visibly, with
    a TimeoutError) instead of hanging forever.  Override with
    ``SCRAPER_TIMEOUT_SECONDS``.
    """
    return int(os.environ.get("SCRAPER_TIMEOUT_SECONDS", "60")) * 1000


@contextmanager
def browser_context() -> Generator[BrowserContext, None, None]:
    """Launch a browser and yield a context for scraping.

    One context is shared across the whole run (table of contents *and* every
    article), so the Cloudflare clearance cookie earned on the first page is
    reused for the rest instead of re-challenging on each request.  A default
    timeout bounds every operation so a stuck page cannot hang the job.

    Use as a context manager so the browser and Playwright subprocess are
    always cleaned up::

        with browser_context() as ctx:
            ...
    """
    pw = sync_playwright().start()
    # channel="chromium" selects the full browser so headless uses the new
    # headless mode (not chrome-headless-shell); both modes then present the
    # same fingerprint Cloudflare accepts.
    browser = pw.chromium.launch(
        channel="chromium",
        headless=_headless(),
        args=LAUNCH_ARGS,
    )
    try:
        context = browser.new_context(user_agent=USER_AGENT)
        timeout = _timeout_ms()
        context.set_default_navigation_timeout(timeout)
        context.set_default_timeout(timeout)
        yield context
    finally:
        browser.close()
        pw.stop()
