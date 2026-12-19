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


def _headless() -> bool:
    """Whether to launch Chromium headless.

    Default is headful: Cloudflare's managed (invisible) challenge passes far
    more often for a real-looking headful browser than for headless Chromium,
    which it detects regardless of user agent.  In Docker we run headful under
    Xvfb (see the Dockerfile).  Set ``SCRAPER_HEADLESS=1`` for environments
    without a display where headful cannot start.
    """
    return os.environ.get("SCRAPER_HEADLESS", "0") == "1"


@contextmanager
def browser_context() -> Generator[BrowserContext, None, None]:
    """Launch a browser and yield a context for scraping.

    One context is shared across the whole run (table of contents *and* every
    article), so the Cloudflare clearance cookie earned on the first page is
    reused for the rest instead of re-challenging on each request.

    Use as a context manager so the browser and Playwright subprocess are
    always cleaned up::

        with browser_context() as ctx:
            ...
    """
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=_headless())
    try:
        yield browser.new_context(user_agent=USER_AGENT)
    finally:
        browser.close()
        pw.stop()
