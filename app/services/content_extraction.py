"""Extract user-submitted text, public article pages, and research PDFs.

This module only prepares source text. It does not judge claims or generate verdicts.
"""
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

MAX_SOURCE_BYTES = 10 * 1024 * 1024
MAX_EXTRACTED_CHARS = 100_000
REQUEST_TIMEOUT = (5, 15)
USER_AGENT = "CredoLensBot/1.0 (user-requested article text extraction)"


class ContentExtractionError(ValueError):
    """A safe, user-displayable content extraction error."""


def _validate_public_url(url):
    if not isinstance(url, str) or len(url) > 2048:
        raise ContentExtractionError("Enter a valid public article URL.")
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ContentExtractionError("Only public http:// and https:// article URLs are supported.")
    if parsed.username or parsed.password:
        raise ContentExtractionError("Article URLs must not contain a username or password.")
    if parsed.port not in (None, 80, 443):
        raise ContentExtractionError("This article URL uses an unsupported port.")
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise ContentExtractionError("Private network addresses cannot be checked.")
    try:
        addresses = {ipaddress.ip_address(host)}
    except ValueError:
        try:
            addresses = {
                ipaddress.ip_address(item[4][0])
                for item in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
            }
        except OSError as exc:
            raise ContentExtractionError("The article website could not be reached.") from exc
    if not addresses or any(
        address.is_private or address.is_loopback or address.is_link_local
        or address.is_reserved or address.is_multicast or address.is_unspecified
        for address in addresses
    ):
        raise ContentExtractionError("Private network addresses cannot be checked.")
    return parsed


def extract_article(url):
    current_url = url.strip()
    response = None
    try:
        for _ in range(4):
            parsed = _validate_public_url(current_url)
            response = requests.get(
                current_url,
                headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
                timeout=REQUEST_TIMEOUT,
                stream=True,
                allow_redirects=False,
            )
            if response.is_redirect:
                location = response.headers.get("Location")
                response.close()
                if not location:
                    raise ContentExtractionError("The article website returned an invalid redirect.")
                current_url = urljoin(current_url, location)
                continue
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "").lower()
            if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
                raise ContentExtractionError("That URL did not return an HTML article page.")
            chunks = []
            total = 0
            for chunk in response.iter_content(64 * 1024):
                total += len(chunk)
                if total > MAX_SOURCE_BYTES:
                    raise ContentExtractionError("The article page is too large to process.")
                chunks.append(chunk)
            html = b"".join(chunks).decode(response.encoding or "utf-8", errors="replace")
            break
        else:
            raise ContentExtractionError("The article page redirected too many times.")
    except ContentExtractionError:
        raise
    except requests.RequestException as exc:
        raise ContentExtractionError("Could not retrieve that article. Check the URL and try again.") from exc
    finally:
        if response is not None:
            response.close()

    soup = BeautifulSoup(html, "html.parser")

    # Prefer publisher-provided article metadata; page chrome must never become
    # the article headline or evidence text.
    def clean(value):
        return re.sub(r"\\s+", " ", str(value or "")).strip()

    metadata_title = ""
    for selector, attribute in (
        ('meta[property="og:title"]', "content"),
        ('meta[name="twitter:title"]', "content"),
        ('meta[name="title"]', "content"),
    ):
        node = soup.select_one(selector)
        if node and clean(node.get(attribute)):
            metadata_title = clean(node.get(attribute))
            break

    structured_articles = []
    for node in soup.select('script[type="application/ld+json"]'):
        try:
            payload = __import__("json").loads(node.string or node.get_text())
        except (ValueError, TypeError):
            continue
        stack = payload if isinstance(payload, list) else [payload]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                graph = item.get("@graph")
                if isinstance(graph, list):
                    stack.extend(graph)
                kind = item.get("@type", [])
                kinds = {kind} if isinstance(kind, str) else set(kind or [])
                if kinds & {"NewsArticle", "Article", "Report", "ScholarlyArticle"}:
                    structured_articles.append(item)

    structured_title = next(
        (clean(item.get("headline") or item.get("name")) for item in structured_articles
         if clean(item.get("headline") or item.get("name"))),
        "",
    )
    title = metadata_title or structured_title
    if not title:
        title_tag = soup.find("h1")
        title = clean(title_tag.get_text(" ", strip=True)) if title_tag else ""

    # ArticleBody in JSON-LD is preferable to parsing a page-wide <main>.
    structured_body = next(
        (clean(item.get("articleBody")) for item in structured_articles
         if isinstance(item.get("articleBody"), str) and len(clean(item.get("articleBody"))) >= 100),
        "",
    )

    for element in soup(["script", "style", "noscript", "svg", "nav", "footer", "header", "form", "button"]):
        element.decompose()
    for element in soup.select(
        "aside, .advertisement, .ads, .ad, [aria-hidden='true'], "
        "[class*='subscribe'], [id*='subscribe'], [class*='paywall'], "
        "[class*='related'], [class*='recommend'], [class*='newsletter'], "
        "[class*='breadcrumb'], [class*='social'], [class*='share'], "
        "[class*='comment'], [class*='login'], [class*='account'], "
        "[class*='footer'], [class*='navigation'], [class*='most-popular'], "
        "[class*='trending'], [class*='read-more']"
    ):
        element.decompose()

    # Do not fall back to the whole page or generic <main>: those commonly
    # contain recommendation modules and unrelated headlines.
    article = (
        soup.select_one('[itemprop="articleBody"]')
        or soup.select_one("article")
        or soup.select_one(
            ".article-body, .articleBody, .story-content, .story__content, "
            ".article-content, .article__content, .articlebodycontent, "
            "#article-body, #articleBody"
        )
    )
    boilerplate = re.compile(
        r"\\b(?:log\\s*in|log\\s*out|sign\\s*in|sign\\s*out|subscribe|subscription|"
        r"newsletter|cookie preferences|manage cookies|read later|bookmarks|"
        r"customer support|help with your subscription|advertisement|"
        r"you don't have any active subscription|related stories|most read)\\b",
        re.IGNORECASE,
    )
    if structured_body:
        text = structured_body
    elif article is not None:
        blocks = []
        for element in article.find_all(["p", "h2", "h3", "blockquote"], recursive=True):
            value = clean(element.get_text(" ", strip=True))
            if len(value) < 35 or boilerplate.search(value):
                continue
            if title and value.casefold() == title.casefold():
                continue
            blocks.append(value)
        text = "\\n\\n".join(dict.fromkeys(blocks))
    else:
        raise ContentExtractionError(
            "We couldn't isolate the article body on this page. Try pasting the article text instead."
        )

    text = text[:MAX_EXTRACTED_CHARS].strip()
    if len(text) < 100:
        raise ContentExtractionError(
            "Not enough readable article text was found. Try pasting the article text instead."
        )

    # If the page exposes conflicting headline metadata, fail closed rather
    # than silently analysing a recommendation or a different article.
    if metadata_title and structured_title:
        normalized_meta = re.sub(r"\\W+", " ", metadata_title.casefold()).strip()
        normalized_structured = re.sub(r"\\W+", " ", structured_title.casefold()).strip()
        if normalized_meta and normalized_structured and (
            normalized_meta not in normalized_structured
            and normalized_structured not in normalized_meta
        ):
            raise ContentExtractionError(
                "The page's headline metadata is inconsistent. Paste the article text to continue."
            )

    return {"title": title[:300], "text": text, "source_url": current_url}


def extract_pdf(file_storage):
    if not file_storage or not file_storage.filename:
        raise ContentExtractionError("Choose a research PDF first.")
    if not file_storage.filename.lower().endswith(".pdf"):
        raise ContentExtractionError("Only PDF files are supported.")
    raw = file_storage.stream.read(MAX_SOURCE_BYTES + 1)
    if len(raw) > MAX_SOURCE_BYTES:
        raise ContentExtractionError("The PDF must be 10 MB or smaller.")
    if not raw.startswith(b"%PDF-"):
        raise ContentExtractionError("The uploaded file is not a valid PDF.")
    try:
        from io import BytesIO
        reader = PdfReader(BytesIO(raw), strict=True)
        if reader.is_encrypted:
            raise ContentExtractionError("Password-protected PDFs are not supported yet.")
        pages = []
        for page in reader.pages[:100]:
            pages.append(page.extract_text() or "")
        text = "\n\n".join(pages)[:MAX_EXTRACTED_CHARS].strip()
        metadata = reader.metadata
        title = str(metadata.title or file_storage.filename) if metadata else file_storage.filename
    except ContentExtractionError:
        raise
    except Exception as exc:
        raise ContentExtractionError("The PDF could not be read. Try a text-based PDF.") from exc
    if len(text) < 100:
        raise ContentExtractionError("This PDF has too little extractable text. Scanned PDFs need OCR, which is not connected yet.")
    doi_match = re.search(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+", text, re.IGNORECASE)
    doi = doi_match.group(0).rstrip(".,;") if doi_match else None
    return {
        "title": title[:300],
        "text": text,
        "doi": doi,
        "page_count": len(reader.pages),
        "source_type": "research_pdf",
    }


def prepare_pasted_text(text):
    if not isinstance(text, str):
        raise ContentExtractionError("Paste the text you want to check.")
    cleaned = text.strip()
    if len(cleaned) < 20:
        raise ContentExtractionError("Please provide at least 20 characters of text.")
    if len(cleaned) > 50_000:
        raise ContentExtractionError("Pasted text must be 50,000 characters or fewer.")
    return {"title": "Pasted text", "text": cleaned, "source_type": "pasted_text"}
