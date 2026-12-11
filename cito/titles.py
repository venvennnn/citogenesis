"""Validate the article input: an English Wikipedia title or URL."""

from urllib.parse import unquote, urlparse


class ArticleInputError(ValueError):
    pass


def parse_article(value: str) -> str:
    raw = value.strip()
    if not raw:
        raise ArticleInputError("article must be an en.wikipedia.org title or URL")
    if raw.startswith("http://") or raw.startswith("https://"):
        parsed = urlparse(raw)
        if parsed.netloc != "en.wikipedia.org" or not parsed.path.startswith("/wiki/"):
            raise ArticleInputError("article must be an en.wikipedia.org title or URL")
        title = unquote(parsed.path.removeprefix("/wiki/"))
    else:
        if "://" in raw or "/" in raw:
            raise ArticleInputError("article must be an en.wikipedia.org title or URL")
        title = raw
    title = title.replace("_", " ").strip()
    if not title or len(title) > 300 or title.startswith("#"):
        raise ArticleInputError("article must be an en.wikipedia.org title or URL")
    return title


def parse_phrase(value: str) -> str:
    phrase = value.strip()
    if not 3 <= len(phrase) <= 200:
        raise ArticleInputError("phrase must be 3–200 characters")
    return phrase
