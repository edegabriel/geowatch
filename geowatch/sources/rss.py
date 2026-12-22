"""Collecteur de flux RSS 2.0, Atom et RDF 1.0."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import html
import logging
import re
import xml.etree.ElementTree as ET

import requests

from ..config import FeedConfig
from ..models import Article, sanitize_http_url

logger = logging.getLogger(__name__)

USER_AGENT = "GeoWatchBot/0.1 (+https://github.com/local/geowatch; RSS aggregator)"
MAX_FEED_BYTES = 5 * 1024 * 1024  # 5 MiB max par flux RSS
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _read_limited_bytes(resp: requests.Response, max_bytes: int = MAX_FEED_BYTES) -> bytes:
    """Lit une réponse HTTP en streaming en refusant tout corps dépassant `max_bytes`."""
    content_length = resp.headers.get("Content-Length")
    if content_length:
        try:
            if int(content_length) > max_bytes:
                raise ValueError(f"Réponse trop volumineuse ({content_length} octets > {max_bytes})")
        except ValueError as exc:
            if "trop volumineuse" in str(exc):
                raise
    chunks: list[bytes] = []
    total = 0
    for chunk in resp.iter_content(chunk_size=65536):
        if not chunk:
            continue
        total += len(chunk)
        if total > max_bytes:
            raise ValueError(f"Flux dépassant la taille maximale autorisée ({max_bytes} octets)")
        chunks.append(chunk)
    return b"".join(chunks)


def clean_html_text(raw: str, max_len: int = 450) -> str:
    """Supprime les balises HTML, décode les entités et tronque proprement."""
    if not raw:
        return ""
    text = html.unescape(_HTML_TAG_RE.sub(" ", raw))
    text = " ".join(text.split())
    if len(text) > max_len:
        text = text[: max_len - 1].rsplit(" ", 1)[0] + "…"
    return text


def parse_feed_date(raw: str | None) -> datetime:
    """Parse une date RFC 2822 ou ISO 8601 en datetime UTC."""
    if not raw:
        return datetime.now(timezone.utc)
    cleaned = raw.strip()
    try:
        dt = parsedate_to_datetime(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        pass

    try:
        iso = cleaned.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _find_child_text(elem: ET.Element, candidate_names: tuple[str, ...]) -> str:
    for child in elem:
        if _local_name(child.tag) in candidate_names and child.text:
            return child.text.strip()
    return ""


def _find_atom_link(elem: ET.Element) -> str:
    fallback = ""
    for child in elem:
        if _local_name(child.tag) == "link":
            href = child.attrib.get("href", "").strip()
            rel = child.attrib.get("rel", "alternate").strip()
            if href and rel == "alternate":
                return href
            if href and not fallback:
                fallback = href
            if child.text and child.text.strip():
                return child.text.strip()
    return fallback


def parse_rss_xml(xml_bytes: bytes, feed: FeedConfig) -> list[Article]:
    """Parse un document XML RSS 2.0, Atom ou RDF 1.0 en liste d'Article."""
    root = ET.fromstring(xml_bytes)
    root_name = _local_name(root.tag)
    articles: list[Article] = []

    if root_name == "feed":
        # Atom
        entries = [c for c in root if _local_name(c.tag) == "entry"]
        for entry in entries:
            title = clean_html_text(_find_child_text(entry, ("title",)), max_len=280)
            link = sanitize_http_url(_find_atom_link(entry))
            summary = clean_html_text(
                _find_child_text(entry, ("summary", "content")), max_len=450
            )
            pub_raw = _find_child_text(entry, ("published", "updated"))
            if not title or not link:
                continue
            articles.append(
                Article(
                    title=title,
                    url=link,
                    source_name=feed.name,
                    published_at=parse_feed_date(pub_raw),
                    summary=summary,
                    lang=feed.lang,
                    source_weight=feed.weight,
                    region_hint=feed.region_hint,
                )
            )
        return articles

    # RSS 2.0 (<rss><channel><item>) ou RDF 1.0 (<rdf:RDF><item>)
    items: list[ET.Element] = []
    if root_name == "rdf":
        items = [c for c in root if _local_name(c.tag) == "item"]
    else:
        for child in root:
            if _local_name(child.tag) == "channel":
                items.extend(c for c in child if _local_name(c.tag) == "item")
        if not items:
            items = [el for el in root.iter() if _local_name(el.tag) == "item"]

    for item in items:
        title = clean_html_text(_find_child_text(item, ("title",)), max_len=280)
        link = sanitize_http_url(_find_child_text(item, ("link",)))
        if not link:
            link = sanitize_http_url(_find_child_text(item, ("guid",)))
        summary = clean_html_text(
            _find_child_text(item, ("description", "summary", "encoded")),
            max_len=450,
        )
        pub_raw = _find_child_text(item, ("pubdate", "date", "published", "updated"))
        if not title or not link:
            continue
        articles.append(
            Article(
                title=title,
                url=link,
                source_name=feed.name,
                published_at=parse_feed_date(pub_raw),
                summary=summary,
                lang=feed.lang,
                source_weight=feed.weight,
                region_hint=feed.region_hint,
            )
        )
    return articles


def fetch_single_rss(feed: FeedConfig, timeout: int = 15) -> list[Article]:
    """Télécharge et parse un flux RSS/Atom/RDF."""
    try:
        with requests.get(
            feed.url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8"},
            timeout=timeout,
            stream=True,
        ) as resp:
            resp.raise_for_status()
            raw_bytes = _read_limited_bytes(resp, max_bytes=MAX_FEED_BYTES)
        return parse_rss_xml(raw_bytes, feed)
    except Exception as exc:
        logger.warning("Échec flux RSS '%s' (%s): %s", feed.name, feed.url, exc)
        return []


def fetch_all_rss(feeds: list[FeedConfig], timeout: int = 15, max_workers: int = 8) -> list[Article]:
    """Télécharge en parallèle tous les flux RSS configurés."""
    if not feeds:
        return []
    results: list[Article] = []
    workers = max(1, min(max_workers, len(feeds)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        future_map = {pool.submit(fetch_single_rss, feed, timeout): feed for feed in feeds}
        for future in as_completed(future_map):
            results.extend(future.result())
    return results
