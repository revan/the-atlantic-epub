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


@contextmanager
def browser_context() -> Generator[BrowserContext, None, None]:
    """Launch a browser and yield a context for scraping.

    Use as a context manager so the browser and Playwright subprocess are
    always cleaned up::

        with browser_context() as ctx:
            ...
    """
    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    try:
        yield browser.new_context(user_agent=USER_AGENT)
    finally:
        browser.close()
        pw.stop()
