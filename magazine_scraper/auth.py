"""HTTP session used for scraping.

There is deliberately no login here.  Two facts make one unnecessary and
one impossible:

* The Atlantic's paywall is a *client-side* metered overlay — full article
  HTML is server-rendered on every request, and the scraper reads the raw
  HTML with BeautifulSoup, so the overlay never applies.  Anonymous requests
  return complete articles.
* The sign-in form is protected by reCAPTCHA, which rejects the submission
  from automation.  A credential flow cannot be made to work.

We fetch with curl_cffi impersonating a real Chrome, rather than driving a
headless browser.  Because the HTML is server-rendered there is no JavaScript
to run; the only thing a browser bought us was getting past Cloudflare's bot
check, and that is a TLS/HTTP2 *fingerprint* gate — Cloudflare serves a 403 to
a default HTTP client but accepts a genuine Chrome fingerprint, even from an IP
it would otherwise challenge.  Impersonating that fingerprint clears it without
a renderer or a display, so the scraper runs anywhere (a NAS included).
"""

import os
from collections.abc import Generator
from contextlib import contextmanager

from curl_cffi.requests import Session

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
)


def _impersonate() -> str:
    """The curl_cffi preset whose TLS/HTTP2 fingerprint we present.

    "chrome" tracks the latest bundled Chrome fingerprint; pin an older one
    (e.g. "chrome124") via ``SCRAPER_IMPERSONATE`` if the site starts rejecting
    the latest.
    """
    return os.environ.get("SCRAPER_IMPERSONATE", "chrome")


def request_timeout() -> int:
    """Per-request timeout in seconds, so a stalled fetch fails rather than hangs.

    Override with ``SCRAPER_TIMEOUT_SECONDS``.
    """
    return int(os.environ.get("SCRAPER_TIMEOUT_SECONDS", "30"))


@contextmanager
def http_session() -> Generator[Session, None, None]:
    """Yield an HTTP session that impersonates Chrome.

    One session is shared across the whole run (the table of contents *and*
    every article), so cookies — any Cloudflare clearance included — are reused
    instead of being re-negotiated on each request.

    Use as a context manager so the session is always closed::

        with http_session() as session:
            ...
    """
    session = Session(impersonate=_impersonate())
    session.headers["User-Agent"] = USER_AGENT
    try:
        yield session
    finally:
        session.close()
