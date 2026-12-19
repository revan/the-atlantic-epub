from pathlib import Path
from unittest.mock import MagicMock

import pytest

from magazine_scraper.models import Article
from magazine_scraper.scraper import BlockedError, scrape_article, scrape_toc

FIXTURES_DIR = Path(__file__).parent / "fixtures"

BLOCKED_HTML = """
<html><head><title>Your access has been blocked – The Atlantic</title></head>
<body><h1>Your access has been blocked.</h1></body></html>
"""


def make_session(text: str, status_code: int = 200) -> MagicMock:
    """A mock HTTP session whose every GET returns the given HTML and status."""
    session = MagicMock()
    session.get.return_value = MagicMock(status_code=status_code, text=text, content=b"")
    return session


@pytest.fixture()
def toc_html() -> str:
    return (FIXTURES_DIR / "toc_sample.html").read_text()


def test_scrape_toc_extracts_title_and_articles(toc_html: str) -> None:
    toc = scrape_toc("https://www.example.com/magazine/toc/2099/09/", make_session(toc_html))

    assert toc.title == "The Atlantic September 2099"
    assert len(toc.articles) == 3

    assert toc.articles[0].title == "The Rise of Quantum Gardening"
    assert toc.articles[1].title == "A Brief History of Invisible Bridges"
    assert toc.articles[2].title == "The Last Library on Mars"

    for a in toc.articles:
        assert "/magazine/" in a.url
        assert "/magazine/toc" not in a.url
        assert "/games/" not in a.url


def test_scrape_toc_deduplicates_links(toc_html: str) -> None:
    """The fixture has a duplicate link for the first article; it should appear only once."""
    toc = scrape_toc("https://www.example.com/magazine/toc/2099/09/", make_session(toc_html))

    urls = [a.url for a in toc.articles]
    assert len(urls) == len(set(urls))


def test_scrape_toc_extracts_cover_image_url(toc_html: str) -> None:
    """The fixture has a cover <img> with class IssueDescription_cover__*."""
    toc = scrape_toc("https://www.example.com/magazine/toc/2099/09/", make_session(toc_html))

    assert toc.cover_image_url == "https://cdn.example.com/covers/2099-09-cover.jpg"


def test_scrape_toc_cover_image_url_none_when_missing() -> None:
    """When there is no cover image element, cover_image_url should be None."""
    html = """
    <html><body>
      <h1>No Cover Issue</h1>
      <a href="/magazine/2099/09/article/111/">An Article</a>
    </body></html>
    """
    toc = scrape_toc("https://www.example.com/magazine/toc/2099/09/", make_session(html))
    assert toc.cover_image_url is None


def test_scrape_toc_normalizes_relative_urls(toc_html: str) -> None:
    """Relative hrefs should be expanded to absolute URLs."""
    toc = scrape_toc("https://www.example.com/magazine/toc/2099/09/", make_session(toc_html))

    last = toc.articles[-1]
    assert last.title == "The Last Library on Mars"
    assert last.url.startswith("https://")
    assert "/magazine/2099/09/the-last-library-on-mars/333333/" in last.url


def test_scrape_toc_raises_on_block_page() -> None:
    with pytest.raises(BlockedError):
        scrape_toc("https://www.example.com/magazine/toc/2099/09/", make_session(BLOCKED_HTML))


def test_scrape_toc_raises_on_403(toc_html: str) -> None:
    with pytest.raises(BlockedError, match="403"):
        scrape_toc(
            "https://www.example.com/magazine/toc/2099/09/",
            make_session(toc_html, status_code=403),
        )


@pytest.fixture()
def article_html() -> str:
    return (FIXTURES_DIR / "article_sample.html").read_text()


@pytest.fixture()
def scraped_article(article_html: str) -> Article:
    """Run scrape_article with the fixture and return the populated Article."""
    article = Article(
        title="The Quantum Gardening Revolution",
        url="https://example.com/magazine/2099/09/quantum-gardening/111111/",
    )
    scrape_article(article, make_session(article_html))
    return article


def test_scrape_article_extracts_body_paragraphs(scraped_article: Article) -> None:
    """Content should include the real article paragraphs."""
    assert scraped_article.content is not None
    assert scraped_article.content != ""
    assert "group of Martian settlers" in scraped_article.content
    assert "quantum-entangled seeds" in scraped_article.content
    assert "The debate would rage for decades to come." in scraped_article.content


def test_scrape_article_strips_hyperlinks(scraped_article: Article) -> None:
    """Hyperlink tags should be removed but their text content kept."""
    assert scraped_article.content is not None
    # The link text is preserved
    assert "Nova Terra University" in scraped_article.content
    # The <a> tag and href are gone
    assert "<a " not in scraped_article.content
    assert "example.com/university" not in scraped_article.content


def test_scrape_article_omits_images(scraped_article: Article) -> None:
    """Inline image blocks should not appear in the output."""
    assert scraped_article.content is not None
    assert "quantum-garden.jpg" not in scraped_article.content
    assert "quantum garden on Mars" not in scraped_article.content
    assert "<img" not in scraped_article.content


def test_scrape_article_skips_boilerplate(scraped_article: Article) -> None:
    """Newsletter promo and print-edition credit should be excluded."""
    assert scraped_article.content is not None
    assert "Galactic Digest newsletter" not in scraped_article.content
    assert "Seeds of Tomorrow" not in scraped_article.content
    assert "print edition" not in scraped_article.content


def test_scrape_article_preserves_emphasis(scraped_article: Article) -> None:
    """<em> tags for italics should remain in the output HTML."""
    assert scraped_article.content is not None
    assert "<em>" in scraped_article.content
    assert "The Martian Agricultural" in scraped_article.content


def test_scrape_article_extracts_subtitle(scraped_article: Article) -> None:
    """Subtitle should be extracted from the article header."""
    assert scraped_article.subtitle == "Can photon-powered compost save the solar system?"


def test_scrape_article_extracts_author(scraped_article: Article) -> None:
    """Author should be extracted from the article header."""
    assert scraped_article.author == "Zara Nova"


def test_scrape_article_raises_on_block_page() -> None:
    article = Article(title="Blocked", url="https://example.com/magazine/2099/09/x/1/")
    with pytest.raises(BlockedError):
        scrape_article(article, make_session(BLOCKED_HTML))
    assert article.content is None


def test_scrape_article_raises_on_403(article_html: str) -> None:
    article = Article(title="Blocked", url="https://example.com/magazine/2099/09/x/1/")
    with pytest.raises(BlockedError, match="403"):
        scrape_article(article, make_session(article_html, status_code=403))


@pytest.fixture()
def multi_hr_html() -> str:
    return (FIXTURES_DIR / "article_multi_hr.html").read_text()


@pytest.fixture()
def scraped_multi_hr_article(multi_hr_html: str) -> Article:
    """Run scrape_article on the multi-<hr> fixture."""
    article = Article(
        title="Multi-Section Article",
        url="https://example.com/magazine/2099/09/multi-section/999999/",
    )
    scrape_article(article, make_session(multi_hr_html))
    return article


def test_scrape_article_with_multiple_hrs(scraped_multi_hr_article: Article) -> None:
    """Content after mid-article <hr> dividers must be preserved."""
    assert scraped_multi_hr_article.content is not None
    # First section paragraph
    assert "ambassador to Italy" in scraped_multi_hr_article.content
    # Second section paragraph (was previously truncated)
    assert (
        "But here she was in a Senate hearing room in October" in scraped_multi_hr_article.content
    )
    # Third paragraph
    assert "captures all sections of long-form articles" in scraped_multi_hr_article.content


def test_scrape_article_multi_hr_skips_boilerplate(
    scraped_multi_hr_article: Article,
) -> None:
    """Newsletter boilerplate and print-edition credit should still be excluded."""
    assert scraped_multi_hr_article.content is not None
    assert "One Story to Read Today" not in scraped_multi_hr_article.content
    assert "print edition" not in scraped_multi_hr_article.content
    assert "Sections Test" not in scraped_multi_hr_article.content


def test_scrape_article_multi_hr_extracts_subtitle_and_author(
    scraped_multi_hr_article: Article,
) -> None:
    """Subtitle and author should be extracted from the multi-<hr> fixture."""
    assert scraped_multi_hr_article.subtitle == "An article with mid-body horizontal rules."
    assert scraped_multi_hr_article.author == "Test Writer"
