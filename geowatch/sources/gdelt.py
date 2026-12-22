"""Collecteur GDELT Project 2.0 Doc API (gratuit, sans clé API, couverture mondiale)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import logging

import requests

from ..config import GdeltConfig, GdeltQueryConfig
from ..models import Article, sanitize_http_url
from ..translator import normalize_lang_code

logger = logging.getLogger(__name__)

GDELT_DOC_ENDPOINT = "https://api.gdeltproject.org/api/v2/doc/doc"
USER_AGENT = "GeoWatchBot/0.1 (+https://github.com/local/geowatch)"
MAX_GDELT_BYTES = 5 * 1024 * 1024  # 5 MiB max par réponse JSON GDELT


def _read_limited_json(resp: requests.Response, max_bytes: int = MAX_GDELT_BYTES) -> object:
    """Lit une réponse JSON en streaming en appliquant un plafond de taille."""
    content_length = resp.headers.get("Content-Length")
    if content_length:
        try:
            if int(content_length) > max_bytes:
                raise ValueError(f"Réponse GDELT trop volumineuse ({content_length} octets > {max_bytes})")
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
            raise ValueError(f"Réponse GDELT dépassant la taille maximale autorisée ({max_bytes} octets)")
        chunks.append(chunk)
    return json.loads(b"".join(chunks).decode("utf-8", errors="replace"))


def parse_gdelt_seendate(raw: str | None) -> datetime:
    """Parse le format GDELT `YYYYMMDDTHHMMSSZ` en datetime UTC."""
    if not raw:
        return datetime.now(timezone.utc)
    cleaned = raw.strip()
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%d%H%M%S"):
        try:
            return datetime.strptime(cleaned, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return datetime.now(timezone.utc)


def parse_gdelt_payload(payload: dict, query_cfg: GdeltQueryConfig) -> list[Article]:
    """Convertit un payload JSON GDELT (`articles`) en liste d'Article."""
    raw_articles = payload.get("articles") or []
    articles: list[Article] = []
    for item in raw_articles:
        title = (item.get("title") or "").strip()
        url = sanitize_http_url(item.get("url") or "")
        if not title or not url:
            continue
        domain = (item.get("domain") or "GDELT").strip()
        lang_raw = (item.get("language") or "English").strip()
        lang = normalize_lang_code(lang_raw)
        source_country = (item.get("sourcecountry") or "").strip()
        summary = f"Source: {domain}" + (f" ({source_country})" if source_country else "")
        articles.append(
            Article(
                title=title,
                url=url,
                source_name=f"{domain} (GDELT)",
                published_at=parse_gdelt_seendate(item.get("seendate")),
                summary=summary,
                lang=lang,
                source_weight=query_cfg.weight,
                region_hint="Monde",
            )
        )
    return articles


def fetch_gdelt_query(
    query_cfg: GdeltQueryConfig,
    timespan: str = "24h",
    max_records: int = 35,
    timeout: int = 15,
) -> list[Article]:
    """Exécute une requête GDELT 2.0 Doc API."""
    params = {
        "query": query_cfg.query,
        "mode": "ArtList",
        "format": "json",
        "maxrecords": str(max_records),
        "timespan": timespan,
        "sort": "HybridRel",
    }
    try:
        with requests.get(
            GDELT_DOC_ENDPOINT,
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            stream=True,
        ) as resp:
            resp.raise_for_status()
            payload = _read_limited_json(resp, max_bytes=MAX_GDELT_BYTES)
        if not isinstance(payload, dict):
            return []
        return parse_gdelt_payload(payload, query_cfg)
    except Exception as exc:
        logger.warning("Échec requête GDELT '%s': %s", query_cfg.name, exc)
        return []


def fetch_all_gdelt(
    gdelt_cfg: GdeltConfig,
    timeout: int = 15,
    max_workers: int = 4,
) -> list[Article]:
    """Collecte en parallèle toutes les requêtes GDELT configurées."""
    if not gdelt_cfg.enabled or not gdelt_cfg.queries:
        return []
    workers = max(1, min(max_workers, len(gdelt_cfg.queries)))
    if workers == 1:
        return fetch_gdelt_query(
            gdelt_cfg.queries[0],
            timespan=gdelt_cfg.timespan,
            max_records=gdelt_cfg.max_records_per_query,
            timeout=timeout,
        )
    articles: list[Article] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(
                fetch_gdelt_query,
                query_cfg,
                gdelt_cfg.timespan,
                gdelt_cfg.max_records_per_query,
                timeout,
            )
            for query_cfg in gdelt_cfg.queries
        ]
        for future in as_completed(futures):
            articles.extend(future.result())
    return articles
