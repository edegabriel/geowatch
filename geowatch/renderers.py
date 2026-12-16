"""Génération des rapports (JSON, Markdown, HTML autonome pour email/archives, messages Telegram/Discord)."""

from __future__ import annotations

from datetime import datetime
from html import escape
import json
from zoneinfo import ZoneInfo

from jinja2 import Template

from .models import DigestReport, NewsCluster
from .translator import get_language_info, normalize_lang_code


def _format_local_time(dt: datetime, tz_name: str) -> str:
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    return dt.astimezone(tz).strftime("%d/%m/%Y %H:%M %Z")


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
    dt_label = _format_local_time(report.generated_at, tz_name)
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
            display_title = lead.title_fr or lead.title
            crit_badge = " **[ALERTE CRITIQUE]**" if cluster.is_critical else ""
            lines.append(f"### {idx}. [{display_title}]({lead.url}){crit_badge}")
            lines.append(
                f"- **Score :** {cluster.score:.0f}/100 ({cluster.source_count} source(s) : {', '.join(cluster.sources[:4])})"
            )
            lines.append(f"- **Contexte :** {_cluster_tags_text(cluster)}")
            display_summary = lead.summary_fr or lead.summary
            if display_summary:
                lang_info = get_language_info(lead.lang)
                lines.append(
                    f"- **Résumé ({lang_info.flag} {lang_info.label}) :** {display_summary}"
                )
            if len(cluster.articles) > 1:
                others = [f"[{a.source_name}]({a.url})" for a in cluster.articles[1:4]]
                lines.append(f"- **Autres sources :** {' · '.join(others)}")
            lines.append("")

    lines.append("## Tour du monde par région")
    lines.append("")
    for region, clusters in report.by_region.items():
        lines.append(f"### {region}")
        lines.append("")
        for cluster in clusters:
            lead = cluster.lead_article
            countries = (
                ", ".join(cluster.countries[:3])
                if cluster.countries
                else "International"
            )
            crit = "**[ALERTE]** " if cluster.is_critical else ""
            display_title = lead.title_fr or lead.title
            lines.append(
                f"- {crit}**[{countries}]** [{display_title}]({lead.url}) — *{lead.source_name}* (score {cluster.score:.0f}, {cluster.source_count} src)"
            )
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def cluster_to_dict(
    cluster: NewsCluster, tz_name: str = "Europe/Paris"
) -> dict[str, object]:
    """Sérialise un NewsCluster pour data.json et l'API JSON."""
    lead = cluster.lead_article
    lang_code = normalize_lang_code(lead.lang)
    lang_info = get_language_info(lang_code)
    display_title = lead.title_fr or lead.title
    display_summary = lead.summary_fr or lead.summary
    return {
        "cluster_id": cluster.cluster_id,
        "title": display_title,
        "original_title": lead.title,
        "url": lead.url,
        "summary": display_summary,
        "original_summary": lead.summary,
        "lang": lang_info.code,
        "lang_label": lang_info.label,
        "lang_flag": lang_info.flag,
        "source_name": lead.source_name,
        "sources": [
            {"name": a.source_name, "url": a.url} for a in cluster.articles[:6]
        ],
        "source_count": cluster.source_count,
        "score": round(cluster.score, 1),
        "is_critical": cluster.is_critical,
        "countries": cluster.countries,
        "regions": cluster.regions,
        "primary_region": cluster.primary_region,
        "organizations": cluster.organizations,
        "topics": cluster.topics,
        "published_at": lead.published_at.isoformat(),
        "published_label": _format_local_time(lead.published_at, tz_name),
    }


def digest_to_dict(
    report: DigestReport,
    tz_name: str = "Europe/Paris",
    live_mode: bool = False,
) -> dict[str, object]:
    """Sérialise un DigestReport complet en dictionnaire JSON-compatible."""
    all_clusters_map: dict[str, NewsCluster] = {}
    for c in report.all_clusters:
        all_clusters_map[c.cluster_id] = c
    for c in report.top_stories:
        all_clusters_map.setdefault(c.cluster_id, c)
    for clusters in report.by_region.values():
        for c in clusters:
            all_clusters_map.setdefault(c.cluster_id, c)

    return {
        "live_mode": live_mode,
        "generated_at": report.generated_at.isoformat(),
        "generated_label": _format_local_time(report.generated_at, tz_name),
        "lookback_hours": report.lookback_hours,
        "total_articles": report.total_articles,
        "total_clusters": report.total_clusters,
        "country_counts": report.country_counts,
        "topic_counts": report.topic_counts,
        "top_stories": [cluster_to_dict(c, tz_name) for c in report.top_stories],
        "by_region": {
            reg: [cluster_to_dict(c, tz_name) for c in clusters]
            for reg, clusters in report.by_region.items()
        },
        "all_clusters": [
            cluster_to_dict(c, tz_name) for c in all_clusters_map.values()
        ],
    }


def render_digest_json(
    report: DigestReport,
    tz_name: str = "Europe/Paris",
    live_mode: bool = False,
) -> str:
    """Sérialise un DigestReport en chaîne JSON UTF-8 pour le site Web (docs/data.json)."""
    payload = digest_to_dict(report, tz_name=tz_name, live_mode=live_mode)
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


_STANDALONE_HTML_TEMPLATE = Template(
    """<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>GeoWatch — Veille Internationale ({{ payload.generated_label }})</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0b1120; color: #f1f5f9; margin: 0; padding: 24px 16px 48px; line-height: 1.55; }
    .container { max-width: 960px; margin: 0 auto; }
    h1 { margin: 0 0 6px; font-size: 1.6rem; }
    h2 { font-size: 1.2rem; margin: 26px 0 12px; border-left: 4px solid #3b82f6; padding-left: 10px; }
    h3 { font-size: 1rem; color: #cbd5e1; margin: 18px 0 8px; }
    .muted { color: #94a3b8; font-size: 0.9rem; }
    .card { background: #111827; border: 1px solid #293548; border-radius: 10px; padding: 14px 16px; margin-bottom: 12px; }
    .card.critical { border-left: 4px solid #ef4444; }
    .card-title a { color: #f1f5f9; font-weight: 700; text-decoration: none; }
    .card-title a:hover { color: #60a5fa; text-decoration: underline; }
    .badge-crit { background: #ef4444; color: #fff; font-size: 0.72rem; font-weight: 700; padding: 2px 7px; border-radius: 5px; margin-right: 6px; }
    .summary { color: #94a3b8; font-size: 0.9rem; margin: 8px 0; }
    ul { list-style: none; padding: 0; margin: 0; }
    li { background: #111827; border: 1px solid #293548; border-radius: 8px; padding: 10px 12px; margin-bottom: 8px; font-size: 0.92rem; }
    li a { color: #93c5fd; text-decoration: none; font-weight: 600; }
  </style>
</head>
<body>
  <div class="container">
    <h1>GeoWatch — Veille Internationale</h1>
    <p class="muted">Mise à jour : <strong>{{ payload.generated_label }}</strong> · Fenêtre : {{ payload.lookback_hours }}h · {{ payload.total_articles }} articles analysés ({{ payload.total_clusters }} événements)</p>

    <h2>À la Une mondiale</h2>
    {% for c in payload.top_stories %}
    <article class="card{% if c.is_critical %} critical{% endif %}">
      <div class="card-title">
        {% if c.is_critical %}<span class="badge-crit">ALERTE CRITIQUE</span>{% endif %}
        <a href="{{ c.url }}" target="_blank" rel="noopener">{{ c.title }}</a>
      </div>
      <div class="muted">{{ c.countries[:4]|join(', ') or 'International' }}{% if c.topics %} · {{ c.topics[:2]|join(', ') }}{% endif %} · {{ c.source_name }} ({{ c.published_label }})</div>
      {% if c.summary %}
      <p class="summary"><span title="Langue d'origine : {{ c.lang_label }}">{{ c.lang_flag }}</span> {{ c.summary }}</p>
      {% endif %}
    </article>
    {% else %}
    <p class="muted">Aucun événement majeur détecté sur cette période.</p>
    {% endfor %}

    <h2>Tour du monde par région</h2>
    {% for region, clusters in payload.by_region.items() %}
    <h3>{{ region }}</h3>
    <ul>
      {% for c in clusters %}
      <li>
        {% if c.is_critical %}<span class="badge-crit">ALERTE</span>{% endif %}
        <strong>[{{ c.countries[:3]|join(', ') or 'International' }}]</strong>
        <a href="{{ c.url }}" target="_blank" rel="noopener">{{ c.title }}</a>
        <span class="muted">— {{ c.source_name }} (score {{ c.score|round|int }})</span>
      </li>
      {% endfor %}
    </ul>
    {% endfor %}
  </div>
</body>
</html>
""",
    autoescape=True,
)


def render_digest_html(
    report: DigestReport,
    tz_name: str = "Europe/Paris",
    live_mode: bool = False,
) -> str:
    """Rend un digest HTML autonome sans JavaScript (adapté aux emails SMTP et archives locales)."""
    payload = digest_to_dict(report, tz_name=tz_name, live_mode=live_mode)
    return _STANDALONE_HTML_TEMPLATE.render(payload=payload)


def render_alert_text(cluster: NewsCluster, tz_name: str = "Europe/Paris") -> str:
    """Formate une alerte critique courte (adaptée Telegram / Discord / console)."""
    lead = cluster.lead_article
    pub_label = _format_local_time(lead.published_at, tz_name)
    countries = (
        ", ".join(cluster.countries[:4]) if cluster.countries else "International"
    )
    topics = ", ".join(cluster.topics[:2]) if cluster.topics else "Actualité majeure"
    lines = [
        f"[ALERTE VEILLE INTERNATIONALE — {cluster.score:.0f}/100]",
        f"Titre : {lead.title_fr or lead.title}",
        f"Zone : {countries} | Thème : {topics}",
        f"Sources ({cluster.source_count}) : {', '.join(cluster.sources[:4])}",
        f"Publication : {pub_label}",
        f"Lien : {lead.url}",
    ]
    display_summary = lead.summary_fr or lead.summary
    if display_summary:
        lang_info = get_language_info(lead.lang)
        lines.insert(4, f"Résumé ({lang_info.flag}) : {display_summary[:220]}")
    return "\n".join(lines)


def render_digest_chat_summary(
    report: DigestReport, tz_name: str = "Europe/Paris"
) -> list[str]:
    """Découpe le digest en messages concis adaptés à Telegram / Discord."""
    dt_label = _format_local_time(report.generated_at, tz_name)
    chunks: list[str] = []

    header = [
        f"DIGEST VEILLE INTERNATIONALE — {dt_label}",
        f"{report.total_articles} articles analysés → {report.total_clusters} événements",
        "",
        "À LA UNE MONDIALE :",
    ]
    for idx, c in enumerate(report.top_stories[:8], start=1):
        lead = c.lead_article
        countries = ", ".join(c.countries[:3]) if c.countries else "Monde"
        crit = "[ALERTE] " if c.is_critical else ""
        display_title = lead.title_fr or lead.title
        header.append(
            f"{idx}. {crit}[{countries}] {display_title} ({c.source_count} src, {c.score:.0f}/100)\n   {lead.url}"
        )
    chunks.append("\n".join(header))

    for region, clusters in report.by_region.items():
        reg_lines = [f"{region.upper()} :"]
        for c in clusters[:5]:
            lead = c.lead_article
            countries = ", ".join(c.countries[:2]) if c.countries else "Intl"
            crit = "[ALERTE] " if c.is_critical else ""
            display_title = lead.title_fr or lead.title
            reg_lines.append(
                f"• {crit}[{countries}] {display_title} — {lead.source_name}\n  {lead.url}"
            )
        chunks.append("\n".join(reg_lines))

    return chunks


def split_message(text: str, max_len: int) -> list[str]:
    """Découpe proprement un message long aux sauts de ligne."""
    if len(text) <= max_len:
        return [text]
    parts: list[str] = []
    current: list[str] = []
    current_len = 0
    for line in text.splitlines():
        add_len = len(line) + 1
        if current and current_len + add_len > max_len:
            parts.append("\n".join(current))
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += add_len
    if current:
        parts.append("\n".join(current))
    return parts


def safe_html_escape(text: str) -> str:
    return escape(text)
