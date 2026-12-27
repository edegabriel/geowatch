"""Déduplication, regroupement multi-sources (clustering) et construction du digest."""

from __future__ import annotations
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from difflib import SequenceMatcher
import hashlib
import re
import unicodedata

from .config import AppConfig
from .geo import REGIONS_ORDER
from .models import Article, DigestReport, NewsCluster

try:
    from rapidfuzz import fuzz as _rapidfuzz
except ImportError:  # pragma: no cover - fallback stdlib
    _rapidfuzz = None

# Constantes de clustering, seuils adaptatifs et corroboration multi-sources
_SHARED_COUNTRY_TOLERANCE = 8.0
_STRONG_GEO_OVERLAP_TOLERANCE = 4.0
_SHARED_ORG_ONLY_TOLERANCE = 5.0
_CROSS_LINGUAL_TOLERANCE = 4.0
_MIN_EFFECTIVE_THRESHOLD = 46.0

_CORROBORATION_BONUS_2_SOURCES = 14.0
_CORROBORATION_BONUS_3_SOURCES = 23.0
_CORROBORATION_EXTRA_PER_SOURCE = 5.0
_MAX_CORROBORATION_BONUS = 35.0
_MIN_REGIONAL_ENTRIES_ALLOWING_TOP_DUP = 2


_STOPWORDS = frozenset(
    {
        "the",
        "a",
        "an",
        "and",
        "or",
        "in",
        "on",
        "at",
        "to",
        "for",
        "of",
        "with",
        "by",
        "from",
        "as",
        "is",
        "are",
        "was",
        "were",
        "over",
        "after",
        "amid",
        "into",
        "new",
        "says",
        "live",
        "le",
        "la",
        "les",
        "un",
        "une",
        "des",
        "du",
        "de",
        "d",
        "et",
        "ou",
        "en",
        "a",
        "au",
        "aux",
        "sur",
        "pour",
        "par",
        "dans",
        "avec",
        "apres",
        "avant",
        "contre",
        "entre",
        "face",
        "selon",
        "est",
        "sont",
        "plus",
        "direct",
        "qui",
        "que",
        "son",
        "ses",
        "leur",
        "leurs",
        "cette",
        "pas",
        "il",
        "lo",
        "gli",
        "di",
        "da",
        "del",
        "della",
        "dello",
        "dei",
        "degli",
        "delle",
        "nel",
        "nella",
        "nello",
        "nei",
        "nelle",
        "sul",
        "sulla",
        "sui",
        "sulle",
        "per",
        "con",
        "tra",
        "fra",
        "che",
        "non",
        "piu",
        "dopo",
        "contro",
        "come",
        "sono",
    }
)


def normalize_title_tokens(title: str) -> str:
    """Normalise un titre pour la comparaison de similarité."""
    nfkd = unicodedata.normalize("NFKD", title.lower())
    ascii_str = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    words = re.findall(r"[a-z0-9]+", ascii_str)
    filtered = [w for w in words if w not in _STOPWORDS and len(w) > 1]
    return " ".join(filtered) if filtered else " ".join(words)


def title_similarity(norm_a: str, norm_b: str) -> float:
    """Retourne un score de similarité entre 0 et 100."""
    if not norm_a or not norm_b:
        return 0.0
    if _rapidfuzz is not None:
        return float(_rapidfuzz.token_set_ratio(norm_a, norm_b))
    # Fallback pure stdlib
    tokens_a = set(norm_a.split())
    tokens_b = set(norm_b.split())
    if tokens_a and tokens_b:
        jaccard = 100.0 * len(tokens_a & tokens_b) / len(tokens_a | tokens_b)
    else:
        jaccard = 0.0
    seq = 100.0 * SequenceMatcher(None, norm_a, norm_b).ratio()
    return max(jaccard, seq)


def _merge_ordered(lists: list[list[str]]) -> list[str]:
    counts: Counter[str] = Counter()
    order: list[str] = []
    for items in lists:
        for item in items:
            if item not in counts:
                order.append(item)
            counts[item] += 1
    return sorted(order, key=lambda val: -counts[val])


def _compute_cluster_id(lead: Article, norm_title: str) -> str:
    country_part = ",".join(sorted(lead.countries[:2]))
    raw = f"{country_part}|{norm_title[:80]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


@dataclass(slots=True)
class _ArticleGroup:
    lead_norm_fr: str
    lead_norm_orig: str
    lead: Article
    lead_countries: frozenset[str]
    lead_orgs: frozenset[str]
    lead_topics: frozenset[str]
    members: list[Article] = field(default_factory=list)


def _deduplicate_articles(articles: list[Article]) -> list[Article]:
    """Trie par score puis date décroissante et déduplique strictement par `article.id`."""
    seen_ids: set[str] = set()
    unique_articles: list[Article] = []
    for art in sorted(
        articles, key=lambda a: (-a.base_score, -a.published_at.timestamp())
    ):
        if art.id in seen_ids:
            continue
        seen_ids.add(art.id)
        unique_articles.append(art)
    return unique_articles


def _effective_similarity_threshold(
    base_threshold: float,
    art: Article,
    art_countries: frozenset[str],
    art_orgs: frozenset[str],
    art_topics: frozenset[str],
    group: _ArticleGroup,
) -> float:
    shared_countries = art_countries & group.lead_countries
    shared_orgs = art_orgs & group.lead_orgs
    shared_topics = art_topics & group.lead_topics

    effective = base_threshold
    if shared_countries:
        effective -= _SHARED_COUNTRY_TOLERANCE
        if len(shared_countries) >= 2 or shared_orgs:
            effective -= _STRONG_GEO_OVERLAP_TOLERANCE
    elif shared_orgs:
        effective -= _SHARED_ORG_ONLY_TOLERANCE

    # Tolérance légère supplémentaire pour les paires multilingues traduites
    # qui partagent déjà un pays/une organisation et une thématique.
    is_cross_lingual = art.lang != group.lead.lang and (
        bool(art.title_fr) or bool(group.lead.title_fr)
    )
    if is_cross_lingual and (shared_countries or shared_orgs) and shared_topics:
        effective -= _CROSS_LINGUAL_TOLERANCE

    return max(_MIN_EFFECTIVE_THRESHOLD, effective)


def _corroboration_bonus(distinct_sources: int) -> float:
    if distinct_sources <= 1:
        return 0.0
    if distinct_sources == 2:
        return _CORROBORATION_BONUS_2_SOURCES
    if distinct_sources == 3:
        return _CORROBORATION_BONUS_3_SOURCES
    return min(
        _MAX_CORROBORATION_BONUS,
        _CORROBORATION_BONUS_3_SOURCES
        + (distinct_sources - 3) * _CORROBORATION_EXTRA_PER_SOURCE,
    )


def _is_cluster_critical(
    cluster_score: float, distinct_sources: int, config: AppConfig
) -> bool:
    if not config.alerts.enabled:
        return False
    return (
        cluster_score >= config.alerts.min_cluster_score
        and distinct_sources >= config.alerts.min_sources_for_alert
    ) or cluster_score >= config.alerts.single_source_override_score


def _build_cluster(group: _ArticleGroup, config: AppConfig) -> NewsCluster:
    members = sorted(
        group.members, key=lambda a: (-a.base_score, -a.published_at.timestamp())
    )
    lead = members[0]
    lead_norm = normalize_title_tokens(lead.title_fr or lead.title) or group.lead_norm_fr
    distinct_sources = len({m.source_name for m in members})

    cluster_score = round(
        min(100.0, lead.base_score + _corroboration_bonus(distinct_sources)), 2
    )
    return NewsCluster(
        cluster_id=_compute_cluster_id(lead, lead_norm),
        lead_article=lead,
        articles=members,
        countries=_merge_ordered([m.countries for m in members]),
        regions=_merge_ordered([m.regions for m in members]),
        organizations=_merge_ordered([m.organizations for m in members]),
        topics=_merge_ordered([m.topics for m in members]),
        matched_keywords=_merge_ordered([m.matched_keywords for m in members])[:12],
        score=cluster_score,
        source_count=distinct_sources,
        is_critical=_is_cluster_critical(cluster_score, distinct_sources, config),
    )


def cluster_articles(articles: list[Article], config: AppConfig) -> list[NewsCluster]:
    """Déduplique et regroupe les articles parlant d'un même événement."""
    if not articles:
        return []

    unique_articles = _deduplicate_articles(articles)
    threshold = float(config.clustering.similarity_threshold)
    max_delta_sec = config.clustering.time_window_hours * 3600

    groups: list[_ArticleGroup] = []
    for art in unique_articles:
        norm_fr = normalize_title_tokens(art.title_fr or art.title)
        norm_orig = normalize_title_tokens(art.title)
        art_countries = frozenset(art.countries)
        art_orgs = frozenset(art.organizations)
        art_topics = frozenset(art.topics)
        placed = False

        for group in groups:
            if (
                abs((art.published_at - group.lead.published_at).total_seconds())
                > max_delta_sec
            ):
                continue

            sim_fr = title_similarity(norm_fr, group.lead_norm_fr)
            sim = (
                max(sim_fr, title_similarity(norm_orig, group.lead_norm_orig))
                if art.lang == group.lead.lang
                else sim_fr
            )

            effective_threshold = _effective_similarity_threshold(
                threshold, art, art_countries, art_orgs, art_topics, group
            )
            if sim >= effective_threshold:
                group.members.append(art)
                placed = True
                break

        if not placed:
            groups.append(
                _ArticleGroup(
                    lead_norm_fr=norm_fr,
                    lead_norm_orig=norm_orig,
                    lead=art,
                    lead_countries=art_countries,
                    lead_orgs=art_orgs,
                    lead_topics=art_topics,
                    members=[art],
                )
            )

    clusters = [_build_cluster(group, config) for group in groups]
    clusters.sort(
        key=lambda c: (
            -c.score,
            -c.source_count,
            -c.lead_article.published_at.timestamp(),
        )
    )
    return clusters


def build_digest_report(
    articles: list[Article],
    config: AppConfig,
    now: datetime | None = None,
) -> DigestReport:
    """Construit le rapport structuré du digest quotidien."""
    now = now or datetime.now(timezone.utc)
    clusters = cluster_articles(articles, config)

    filtered = [c for c in clusters if c.score >= config.digest.min_cluster_score]
    if config.include_topics:
        allowed = set(config.include_topics)
        filtered = [c for c in filtered if any(t in allowed for t in c.topics)]

    top_stories = filtered[: config.digest.top_stories_count]
    top_ids = {c.cluster_id for c in top_stories}

    by_region: dict[str, list[NewsCluster]] = {reg: [] for reg in REGIONS_ORDER}
    by_region["Monde / Transnational"] = []

    for cluster in filtered:
        # Limite la répétition des articles déjà à la Une dans les sections régionales,
        # tout en garantissant au moins 2 entrées par région lorsqu'elles existent.
        region_key = cluster.primary_region
        if region_key not in by_region:
            by_region["Monde / Transnational"].append(cluster)
            continue
        if len(by_region[region_key]) < config.digest.max_per_region:
            if (
                cluster.cluster_id not in top_ids
                or len(by_region[region_key]) < _MIN_REGIONAL_ENTRIES_ALLOWING_TOP_DUP
            ):
                by_region[region_key].append(cluster)

    non_empty_regions = {k: v for k, v in by_region.items() if v}

    country_counts: Counter[str] = Counter()
    topic_counts: Counter[str] = Counter()
    for c in filtered:
        country_counts.update(c.countries)
        topic_counts.update(c.topics)

    return DigestReport(
        generated_at=now,
        lookback_hours=config.digest_lookback_hours,
        total_articles=len(articles),
        total_clusters=len(filtered),
        top_stories=top_stories,
        by_region=non_empty_regions,
        country_counts=dict(country_counts.most_common(15)),
        topic_counts=dict(topic_counts.most_common(10)),
        all_clusters=filtered,
    )
