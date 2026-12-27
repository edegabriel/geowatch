"""Génération des rapports (JSON, Markdown, HTML autonome et alertes console)."""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
import json
from typing import TypedDict

from jinja2 import Environment, Template

from .models import DigestReport, NewsCluster, sanitize_http_url
from .timeutils import format_local_time
from .translator import get_language_info, normalize_lang_code


class SourceLinkPayload(TypedDict):
    name: str
    url: str


class ClusterPayload(TypedDict):
    cluster_id: str
    title: str
    original_title: str
    url: str
    summary: str
    original_summary: str
    lang: str
    lang_label: str
    lang_flag: str
    source_name: str
    sources: list[SourceLinkPayload]
    source_count: int
    score: float
    is_critical: bool
    countries: list[str]
    regions: list[str]
    primary_region: str
    organizations: list[str]
    topics: list[str]
    published_at: str
    published_label: str


class DigestPayload(TypedDict):
    live_mode: bool
    generated_at: str
    generated_label: str
    lookback_hours: int
    total_articles: int
    total_clusters: int
    country_counts: dict[str, int]
    topic_counts: dict[str, int]
    clusters: list[ClusterPayload]
    top_story_ids: list[str]
    by_region_ids: dict[str, list[str]]


def _cluster_tags_text(cluster: NewsCluster) -> str:
    parts: list[str] = []
    if cluster.countries:
        parts.append("Pays : " + ", ".join(cluster.countries[:4]))
    elif cluster.organizations:
        parts.append("Organisations : " + ", ".join(cluster.organizations[:3]))
    else:
        parts.append("Zone : Monde")
    if cluster.topics:
        parts.append("Thème : " + ", ".join(cluster.topics[:2]))
    return " | ".join(parts)


def render_digest_markdown(report: DigestReport, tz_name: str = "Europe/Paris") -> str:
    """Rend le digest quotidien au format Markdown."""
    dt_label = format_local_time(report.generated_at, tz_name)
    lines: list[str] = [
        "# Veille Internationale & Actualités Mondiales",
        f"*Généré le {dt_label} — Fenêtre : {report.lookback_hours}h — {report.total_articles} articles analysés ({report.total_clusters} événements retenus)*",
        "",
    ]

    if report.country_counts:
        top_countries = ", ".join(
            f"**{c}** ({n})" for c, n in list(report.country_counts.items())[:10]
        )
        lines.append(f"**Pays les plus actifs :** {top_countries}")
        lines.append("")

    if report.topic_counts:
        top_topics = ", ".join(
            f"{t} ({n})" for t, n in list(report.topic_counts.items())[:6]
        )
        lines.append(f"**Thématiques dominantes :** {top_topics}")
        lines.append("")

    lines.append("## À la Une mondiale")
    lines.append("")
    if not report.top_stories:
        lines.append("_Aucun événement majeur détecté sur cette période._")
        lines.append("")
    else:
        for idx, cluster in enumerate(report.top_stories, start=1):
            lead = cluster.lead_article
            lang_info = get_language_info(lead.lang)
            display_title = lead.title_fr or lead.title
            safe_url = sanitize_http_url(lead.url)
            crit_badge = " **[ALERTE CRITIQUE]**" if cluster.is_critical else ""
            title_md = f"[{display_title}]({safe_url})" if safe_url else display_title
            lines.append(f"### {idx}. {lang_info.flag} {title_md}{crit_badge}")
            lines.append(
                f"- **Score :** {cluster.score:.0f}/100 ({cluster.source_count} source(s) : {', '.join(cluster.sources[:4])})"
            )
            lines.append(f"- **Contexte :** {_cluster_tags_text(cluster)}")
            display_summary = lead.summary_fr or lead.summary
            if display_summary:
                lines.append(
                    f"- **Résumé ({lang_info.flag} {lang_info.label}) :** {display_summary}"
                )
            else:
                lines.append(f"- **Langue d'origine :** {lang_info.flag} {lang_info.label}")
            if len(cluster.articles) > 1:
                others = [
                    f"[{a.source_name}]({safe_a_url})"
                    for a in cluster.articles[1:4]
                    if (safe_a_url := sanitize_http_url(a.url))
                ]
                if others:
                    lines.append(f"- **Autres sources :** {' · '.join(others)}")
            lines.append("")

    lines.append("## Tour du monde par région")
    lines.append("")
    for region, clusters in report.by_region.items():
        lines.append(f"### {region}")
        lines.append("")
        for cluster in clusters:
            lead = cluster.lead_article
            lang_info = get_language_info(lead.lang)
            countries = (
                ", ".join(cluster.countries[:3])
                if cluster.countries
                else "International"
            )
            crit = "**[ALERTE]** " if cluster.is_critical else ""
            display_title = lead.title_fr or lead.title
            safe_url = sanitize_http_url(lead.url)
            title_md = f"[{display_title}]({safe_url})" if safe_url else display_title
            lines.append(
                f"- {lang_info.flag} {crit}**[{countries}]** {title_md} — *{lead.source_name}* (score {cluster.score:.0f}, {cluster.source_count} src)"
            )
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def cluster_to_dict(
    cluster: NewsCluster, tz_name: str = "Europe/Paris"
) -> ClusterPayload:
    """Sérialise un NewsCluster pour data.json et l'API JSON."""
    lead = cluster.lead_article
    lang_code = normalize_lang_code(lead.lang)
    lang_info = get_language_info(lang_code)
    display_title = lead.title_fr or lead.title
    display_summary = lead.summary_fr or lead.summary
    safe_sources: list[SourceLinkPayload] = [
        {"name": a.source_name, "url": safe_a_url}
        for a in cluster.articles[:6]
        if (safe_a_url := sanitize_http_url(a.url))
    ]
    return {
        "cluster_id": cluster.cluster_id,
        "title": display_title,
        "original_title": lead.title,
        "url": sanitize_http_url(lead.url),
        "summary": display_summary,
        "original_summary": lead.summary,
        "lang": lang_info.code,
        "lang_label": lang_info.label,
        "lang_flag": lang_info.flag,
        "source_name": lead.source_name,
        "sources": safe_sources,
        "source_count": cluster.source_count,
        "score": round(cluster.score, 1),
        "is_critical": cluster.is_critical,
        "countries": cluster.countries,
        "regions": cluster.regions,
        "primary_region": cluster.primary_region,
        "organizations": cluster.organizations,
        "topics": cluster.topics,
        "published_at": lead.published_at.isoformat(),
        "published_label": format_local_time(lead.published_at, tz_name),
    }


def digest_to_dict(
    report: DigestReport,
    tz_name: str = "Europe/Paris",
    live_mode: bool = False,
) -> DigestPayload:
    """Sérialise un DigestReport en dictionnaire JSON dédupliqué.

    Chaque événement est sérialisé une seule fois dans `clusters`, tandis que
    `top_story_ids` et `by_region_ids` ne référencent que leurs identifiants.
    """
    unique_clusters = report.iter_unique_clusters()
    return {
        "live_mode": live_mode,
        "generated_at": report.generated_at.isoformat(),
        "generated_label": format_local_time(report.generated_at, tz_name),
        "lookback_hours": report.lookback_hours,
        "total_articles": report.total_articles,
        "total_clusters": report.total_clusters,
        "country_counts": report.country_counts,
        "topic_counts": report.topic_counts,
        "clusters": [cluster_to_dict(c, tz_name) for c in unique_clusters],
        "top_story_ids": [c.cluster_id for c in report.top_stories],
        "by_region_ids": {
            reg: [c.cluster_id for c in clusters]
            for reg, clusters in report.by_region.items()
        },
    }


def render_digest_json(
    report: DigestReport,
    tz_name: str = "Europe/Paris",
    live_mode: bool = False,
) -> str:
    """Sérialise un DigestReport en JSON compact UTF-8 pour le site Web (docs/data.json)."""
    payload = digest_to_dict(report, tz_name=tz_name, live_mode=live_mode)
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"


@lru_cache(maxsize=1)
def _load_standalone_html_template() -> Template:
    template_source = (
        resources.files("geowatch")
        .joinpath("templates/digest_standalone.html")
        .read_text(encoding="utf-8")
    )
    env = Environment(autoescape=True)
    return env.from_string(template_source)


def render_digest_html(
    report: DigestReport,
    tz_name: str = "Europe/Paris",
    live_mode: bool = False,
) -> str:
    """Rend un digest HTML autonome sans JavaScript (adapté aux archives locales)."""
    payload = digest_to_dict(report, tz_name=tz_name, live_mode=live_mode)
    clusters_by_id: dict[str, ClusterPayload] = {
        c["cluster_id"]: c for c in payload["clusters"]
    }
    html_payload = {
        **payload,
        "top_stories": [
            clusters_by_id[cid]
            for cid in payload["top_story_ids"]
            if cid in clusters_by_id
        ],
        "by_region": {
            reg: [clusters_by_id[cid] for cid in cids if cid in clusters_by_id]
            for reg, cids in payload["by_region_ids"].items()
        },
    }
    return _load_standalone_html_template().render(payload=html_payload)


def render_alert_text(cluster: NewsCluster, tz_name: str = "Europe/Paris") -> str:
    """Formate une alerte critique courte (console / journal local)."""
    lead = cluster.lead_article
    lang_info = get_language_info(lead.lang)
    pub_label = format_local_time(lead.published_at, tz_name)
    countries = (
        ", ".join(cluster.countries[:4]) if cluster.countries else "International"
    )
    topics = ", ".join(cluster.topics[:2]) if cluster.topics else "Actualité majeure"
    lines = [
        f"[ALERTE VEILLE INTERNATIONALE — {cluster.score:.0f}/100]",
        f"Titre ({lang_info.flag} {lang_info.label}) : {lead.title_fr or lead.title}",
        f"Zone : {countries} | Thème : {topics}",
        f"Sources ({cluster.source_count}) : {', '.join(cluster.sources[:4])}",
        f"Publication : {pub_label}",
        f"Lien : {lead.url}",
    ]
    display_summary = lead.summary_fr or lead.summary
    if display_summary:
        lines.insert(4, f"Résumé ({lang_info.flag}) : {display_summary[:220]}")
    return "\n".join(lines)
