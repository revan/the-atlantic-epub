from urllib.parse import urlparse

from bs4 import BeautifulSoup, Tag
from curl_cffi.requests import Session

from magazine_scraper.auth import request_timeout
from magazine_scraper.models import Article, TableOfContents

BLOCKED_TITLE = "Your access has been blocked"


class BlockedError(RuntimeError):
    """The site refused the request (403 or its "access has been blocked" page)."""


def _attr(tag: Tag, name: str) -> str:
    """Return a single attribute value as a string (BeautifulSoup may give a list)."""
    value = tag.get(name)
    if isinstance(value, list):
        return value[0] if value else ""
    return value or ""


def _fetch(session: Session, url: str) -> BeautifulSoup:
    """GET a page; raise BlockedError if the site blocked us, else return parsed HTML."""
    response = session.get(url, timeout=request_timeout())
    if response.status_code == 403:
        raise BlockedError(f"403 Forbidden from {url}")
    soup = BeautifulSoup(response.text, "lxml")
    title_tag = soup.find("title")
    if title_tag is not None and BLOCKED_TITLE in title_tag.get_text():
        raise BlockedError(f"Blocked page served for {url}")
    return soup


def scrape_toc(url: str, session: Session) -> TableOfContents:
    """Scrape the Table of Contents page to extract article URLs.

    Uses the shared session so cookies carry over to the article fetches.
    """
    soup = _fetch(session, url)

    # Extract issue title from the <h1>
    h1 = soup.find("h1")
    raw_title = h1.get_text(strip=True) if isinstance(h1, Tag) else "Unknown Issue"
    title = f"The Atlantic {raw_title}" if raw_title != "Unknown Issue" else raw_title

    # Extract cover image URL (the image beside "In This Issue")
    cover_img = soup.select_one("img[class*='IssueDescription_cover']")
    cover_image_url = _attr(cover_img, "src") if cover_img else None

    # Extract article links: include /magazine/ paths, exclude /magazine/toc and /games/
    seen: set[str] = set()
    articles: list[Article] = []
    for link in soup.select('a[href*="/magazine/"]'):
        href = _attr(link, "href")
        path = urlparse(href).path

        # Filter: must start with /magazine/, must not be /magazine/toc*,
        # must not be bare /magazine/ or /magazine/backissues/
        if not path.startswith("/magazine/"):
            continue
        if path.startswith("/magazine/toc"):
            continue
        if path in ("/magazine/", "/magazine/backissues/"):
            continue

        # Normalize to absolute URL
        if href.startswith("/"):
            href = f"https://www.theatlantic.com{href}"

        text = link.get_text(strip=True)
        if not text:
            continue

        if href in seen:
            continue
        seen.add(href)

        articles.append(Article(title=text, url=href))

    return TableOfContents(title=title, articles=articles, cover_image_url=cover_image_url)


def scrape_article(article: Article, session: Session) -> None:
    """Scrape an individual article page to get its content."""
    soup = _fetch(session, article.url)

    # Extract subtitle from the article header
    desc_el = soup.select_one('div[data-flatplan-description="true"] p')
    if desc_el:
        article.subtitle = desc_el.get_text(strip=True)

    # Extract author from the article header
    author_el = soup.select_one('a[data-flatplan-author-link="true"]')
    if author_el:
        article.author = author_el.get_text(strip=True)

    body = soup.select_one('section[data-flatplan-body="true"]')
    if body is None:
        article.content = ""
        return

    # Remove elements before we iterate: images, promo modules, and the <hr>
    # separator plus everything after it.
    for img_div in body.select('div[data-flatplan-inline_image="true"]'):
        img_div.decompose()
    for promo in body.select('div[data-flatplan-ignore="true"]'):
        promo.decompose()

    # Remove everything from the last <hr> separator onward (print-edition credit,
    # etc.).  Earlier <hr> elements are mid-article section dividers and must be kept.
    hrs = body.select("hr")
    hr = hrs[-1] if hrs else None
    if hr:
        for sibling in list(hr.find_next_siblings()):
            if isinstance(sibling, Tag):
                sibling.decompose()
        hr.decompose()

    # Collect content paragraphs, skipping boilerplate (paragraphs with <small>)
    paragraphs: list[Tag] = []
    for p in body.select('p[data-flatplan-paragraph="true"]'):
        if p.find("small"):
            continue
        paragraphs.append(p)

    # Strip hyperlinks: unwrap <a> tags so their text remains inline
    for p in paragraphs:
        for a_tag in p.select("a"):
            a_tag.unwrap()

    article.content = "\n".join(str(p) for p in paragraphs)
