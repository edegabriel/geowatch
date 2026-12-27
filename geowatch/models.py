"""Modèles de données principaux pour geowatch."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


_TRACKING_PARAMS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "fbclid",
        "gclid",
        "mc_cid",
        "mc_eid",
        "ref",
        "xtor",
    }
)


def sanitize_http_url(url: str) -> str:
    """Retourne l'URL nettoyée uniquement si son schéma est http ou https, sinon chaîne vide."""
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    return raw


def canonicalize_url(url: str) -> str:
    """Normalise une URL en supprimant les paramètres de tracking et ancres."""
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    query_items = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    cleaned = parsed._replace(
        scheme=parsed.scheme.lower() or "https",
        netloc=parsed.netloc.lower(),
        query=urlencode(sorted(query_items)),
        fragment="",
    )
    return urlunparse(cleaned)


def compute_article_id(url: str, title: str) -> str:
    """Calcule un identifiant déterministe SHA-256 tronqué pour un article."""
    canon = canonicalize_url(url)
    base = canon if canon else title.strip().lower()
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:24]


@dataclass(slots=True)
class Article:
    """Représente un article brut puis enrichi par détection géo/thèmes/score."""

    title: str
    url: str
    source_name: str
    published_at: datetime
    summary: str = ""
    title_fr: str = ""
    summary_fr: str = ""
    lang: str = "unknown"
    source_weight: float = 1.0
    region_hint: str = ""
    # Champs enrichis
    id: str = ""
    canonical_url: str = ""
    countries: list[str] = field(default_factory=list)
    regions: list[str] = field(default_factory=list)
    organizations: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    matched_keywords: list[str] = field(default_factory=list)
    base_score: float = 0.0
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        self.title = " ".join(self.title.split())
        self.summary = " ".join(self.summary.split())
        self.title_fr = " ".join(self.title_fr.split())
        self.summary_fr = " ".join(self.summary_fr.split())
        if not self.canonical_url:
            self.canonical_url = canonicalize_url(self.url)
        if not self.id:
            self.id = compute_article_id(self.canonical_url, self.title)
        if self.published_at.tzinfo is None:
            self.published_at = self.published_at.replace(tzinfo=timezone.utc)
        if self.fetched_at.tzinfo is None:
            self.fetched_at = self.fetched_at.replace(tzinfo=timezone.utc)


@dataclass(slots=True)
class NewsCluster:
    """Regroupement d'articles couvrant le même événement international."""

    cluster_id: str
    lead_article: Article
    articles: list[Article] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    regions: list[str] = field(default_factory=list)
    organizations: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    matched_keywords: list[str] = field(default_factory=list)
    score: float = 0.0
    source_count: int = 1
    is_critical: bool = False

    @property
    def sources(self) -> list[str]:
        return list(dict.fromkeys(art.source_name for art in self.articles))

    @property
    def primary_region(self) -> str:
        if self.regions:
            return self.regions[0]
        if self.organizations:
            return "Institutions internationales"
        return "Monde / Transnational"


@dataclass(slots=True)
class DigestReport:
    """Contenu structuré d'un digest quotidien."""

    generated_at: datetime
    lookback_hours: int
    total_articles: int
    total_clusters: int
    top_stories: list[NewsCluster]
    by_region: dict[str, list[NewsCluster]]
    country_counts: dict[str, int]
    topic_counts: dict[str, int]
    all_clusters: list[NewsCluster] = field(default_factory=list)

    def iter_unique_clusters(self) -> list[NewsCluster]:
        """Retourne tous les clusters uniques du rapport en préservant l'ordre."""
        unique: dict[str, NewsCluster] = {}
        for cluster in self.all_clusters:
            unique[cluster.cluster_id] = cluster
        for cluster in self.top_stories:
            unique.setdefault(cluster.cluster_id, cluster)
        for clusters in self.by_region.values():
            for cluster in clusters:
                unique.setdefault(cluster.cluster_id, cluster)
        return list(unique.values())
