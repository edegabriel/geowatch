"""Génération des rapports (Markdown, HTML, messages courts Telegram/Discord et alertes)."""

from __future__ import annotations

from datetime import datetime
from html import escape
import json
from zoneinfo import ZoneInfo

from jinja2 import Template

from .models import DigestReport, NewsCluster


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
            crit_badge = " **[ALERTE CRITIQUE]**" if cluster.is_critical else ""
            lines.append(f"### {idx}. [{lead.title}]({lead.url}){crit_badge}")
            lines.append(
                f"- **Score :** {cluster.score:.0f}/100 ({cluster.source_count} source(s) : {', '.join(cluster.sources[:4])})"
            )
            lines.append(f"- **Contexte :** {_cluster_tags_text(cluster)}")
            if lead.summary:
                lines.append(f"- **Résumé :** {lead.summary}")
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
            lines.append(
                f"- {crit}**[{countries}]** [{lead.title}]({lead.url}) — *{lead.source_name}* (score {cluster.score:.0f}, {cluster.source_count} src)"
            )
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def cluster_to_dict(
    cluster: NewsCluster, tz_name: str = "Europe/Paris"
) -> dict[str, object]:
    """Sérialise un NewsCluster pour l'API JSON et le dashboard Web."""
    lead = cluster.lead_article
    return {
        "cluster_id": cluster.cluster_id,
        "title": lead.title,
        "url": lead.url,
        "summary": lead.summary,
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
    report: DigestReport, tz_name: str = "Europe/Paris"
) -> dict[str, object]:
    """Sérialise un DigestReport complet en dictionnaire JSON-compatible."""
    all_clusters_map: dict[str, NewsCluster] = {}
    for c in report.top_stories:
        all_clusters_map[c.cluster_id] = c
    for clusters in report.by_region.values():
        for c in clusters:
            all_clusters_map.setdefault(c.cluster_id, c)

    return {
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


_HTML_TEMPLATE = Template(
    """<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>GeoWatch — Veille Internationale ({{ dt_label }})</title>
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <div class="container">
    <header class="hero">
      <div>
        <h1>GeoWatch — Veille Internationale</h1>
        <div class="subtitle">
          Mise à jour : <strong>{{ dt_label }}</strong> · Fenêtre : {{ report.lookback_hours }}h
        </div>
      </div>
      <div class="hero-actions">
        {% if live_mode %}
        <button id="refreshBtn" class="btn" type="button">Actualiser la veille</button>
        <span id="refreshStatus" class="status-toast"></span>
        {% endif %}
        <button id="resetFiltersBtn" class="btn btn-ghost" type="button">Réinitialiser les filtres</button>
      </div>
    </header>

    <section class="kpis">
      <div class="kpi"><div class="kpi-value">{{ report.total_articles }}</div><div class="kpi-label">Articles analysés</div></div>
      <div class="kpi"><div class="kpi-value">{{ report.total_clusters }}</div><div class="kpi-label">Événements retenus</div></div>
      <div class="kpi kpi-crit"><div class="kpi-value" id="criticalCount">{{ critical_count }}</div><div class="kpi-label">Alertes critiques</div></div>
      <div class="kpi"><div class="kpi-value">{{ report.country_counts|length }}</div><div class="kpi-label">Pays principaux</div></div>
    </section>

    <section class="controls">
      <div class="control-row">
        <input id="searchInput" class="input" type="search" placeholder="Filtrer par mot-clé, pays, institution (ex: Ukraine, Chine, ONU, sanctions...)" />
        <select id="topicSelect" class="select">
          <option value="">Toutes les thématiques</option>
          {% for topic, count in report.topic_counts.items() %}
          <option value="{{ topic }}">{{ topic }} ({{ count }})</option>
          {% endfor %}
        </select>
        <label class="pill pill-crit" id="criticalToggle">
          <input type="checkbox" id="criticalOnly" style="display:none" />
          <span class="dot-crit"></span> Alertes critiques uniquement
        </label>
      </div>
      <div class="pills" id="regionPills">
        <span class="pill active" data-region="">Toutes régions</span>
        {% for region in report.by_region.keys() %}
        <span class="pill" data-region="{{ region }}">{{ region }}</span>
        {% endfor %}
      </div>
      {% if report.country_counts %}
      <div class="pills" id="countryPills">
        {% for country, count in report.country_counts.items() %}
        <span class="pill" data-country="{{ country }}">{{ country }} ({{ count }})</span>
        {% endfor %}
      </div>
      {% endif %}
    </section>

    <h2>À la Une mondiale</h2>
    <div id="topStoriesGrid" class="grid"></div>
    <div id="noResults" class="empty-msg" style="display:none;">Aucun événement ne correspond à vos filtres.</div>

    <h2>Tour du monde par région</h2>
    <div id="regionsContainer"></div>
  </div>

  <script>
    const DATA = {{ payload_json }};
    const LIVE_MODE = {{ 'true' if live_mode else 'false' }};

    const state = { query: '', topic: '', region: '', country: '', criticalOnly: false };

    function escapeHtml(s) {
      return String(s || '')
        .replace(/&/g, '&amp;').replace(/</g, '&lt;')
        .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    function matchesCluster(c) {
      if (state.criticalOnly && !c.is_critical) return false;
      if (state.region && c.primary_region !== state.region && !(c.regions || []).includes(state.region)) return false;
      if (state.country && !(c.countries || []).includes(state.country)) return false;
      if (state.topic && !(c.topics || []).includes(state.topic)) return false;
      if (state.query) {
        const hay = [
          c.title, c.summary, c.source_name,
          ...(c.countries || []), ...(c.organizations || []), ...(c.topics || [])
        ].join(' ').toLowerCase();
        if (!hay.includes(state.query)) return false;
      }
      return true;
    }

    function renderCard(c) {
      const countries = (c.countries || []).slice(0, 4).join(', ') || 'International';
      const topics = (c.topics || []).slice(0, 2).join(', ');
      const otherLinks = (c.sources || []).slice(1, 4)
        .map(s => `<a href="${escapeHtml(s.url)}" target="_blank" rel="noopener">${escapeHtml(s.name)}</a>`)
        .join('');
      return `
        <article class="card ${c.is_critical ? 'critical' : ''}">
          <div class="card-top">
            <div class="card-badges">
              ${c.is_critical ? '<span class="badge badge-crit">ALERTE CRITIQUE</span>' : ''}
            </div>
            <span class="badge badge-src">${c.source_count} source(s) · ${escapeHtml(c.published_label)}</span>
          </div>
          <div class="card-title"><a href="${escapeHtml(c.url)}" target="_blank" rel="noopener">${escapeHtml(c.title)}</a></div>
          <div class="card-tags"><strong>${escapeHtml(countries)}</strong>${topics ? ' · <span class="tag-topic">' + escapeHtml(topics) + '</span>' : ''}</div>
          ${c.summary ? `<p class="summary">${escapeHtml(c.summary)}</p>` : ''}
          <div class="sources-links">
            <span>Principal : <strong>${escapeHtml(c.source_name)}</strong></span>
            ${otherLinks ? ' · Aussi sur : ' + otherLinks : ''}
          </div>
        </article>
      `;
    }

    function render() {
      const hasActiveFilter = Boolean(state.query || state.topic || state.region || state.country || state.criticalOnly);
      const pool = hasActiveFilter ? (DATA.all_clusters || DATA.top_stories || []) : (DATA.top_stories || []);
      const filteredTop = pool.filter(matchesCluster);

      const grid = document.getElementById('topStoriesGrid');
      const noRes = document.getElementById('noResults');
      if (filteredTop.length === 0) {
        grid.innerHTML = '';
        noRes.style.display = 'block';
      } else {
        noRes.style.display = 'none';
        grid.innerHTML = filteredTop.map(renderCard).join('');
      }

      const regContainer = document.getElementById('regionsContainer');
      const entries = Object.entries(DATA.by_region || {});
      const blocks = [];
      for (const [region, clusters] of entries) {
        if (state.region && state.region !== region) continue;
        const matched = clusters.filter(matchesCluster);
        if (!matched.length) continue;
        const itemsHtml = matched.map(c => {
          const countries = (c.countries || []).slice(0, 3).join(', ') || 'International';
          const critBadge = c.is_critical ? '<span class="badge badge-crit">ALERTE</span> ' : '';
          return `<li class="region-item ${c.is_critical ? 'critical' : ''}">${critBadge}<strong>[${escapeHtml(countries)}]</strong> <a href="${escapeHtml(c.url)}" target="_blank" rel="noopener">${escapeHtml(c.title)}</a> <span class="subtitle">— ${escapeHtml(c.source_name)} (score ${Math.round(c.score)})</span></li>`;
        }).join('');
        blocks.push(`<div class="region-block"><h3>${escapeHtml(region)}</h3><ul class="region-list">${itemsHtml}</ul></div>`);
      }
      regContainer.innerHTML = blocks.join('') || '<div class="empty-msg">Aucune actualité régionale pour ces filtres.</div>';
    }

    document.getElementById('searchInput').addEventListener('input', (e) => {
      state.query = e.target.value.trim().toLowerCase();
      render();
    });

    document.getElementById('topicSelect').addEventListener('change', (e) => {
      state.topic = e.target.value;
      render();
    });

    document.getElementById('criticalToggle').addEventListener('click', () => {
      state.criticalOnly = !state.criticalOnly;
      document.getElementById('criticalToggle').classList.toggle('active', state.criticalOnly);
      render();
    });

    document.getElementById('regionPills').addEventListener('click', (e) => {
      const pill = e.target.closest('.pill');
      if (!pill) return;
      state.region = pill.dataset.region || '';
      document.querySelectorAll('#regionPills .pill').forEach(p => p.classList.remove('active'));
      pill.classList.add('active');
      render();
    });

    const countryPills = document.getElementById('countryPills');
    if (countryPills) {
      countryPills.addEventListener('click', (e) => {
        const pill = e.target.closest('.pill');
        if (!pill) return;
        const clicked = pill.dataset.country || '';
        state.country = (state.country === clicked) ? '' : clicked;
        document.querySelectorAll('#countryPills .pill').forEach(p => {
          p.classList.toggle('active', p.dataset.country === state.country && state.country !== '');
        });
        render();
      });
    }

    document.getElementById('resetFiltersBtn').addEventListener('click', () => {
      state.query = ''; state.topic = ''; state.region = ''; state.country = ''; state.criticalOnly = false;
      document.getElementById('searchInput').value = '';
      document.getElementById('topicSelect').value = '';
      document.getElementById('criticalToggle').classList.remove('active');
      document.querySelectorAll('#regionPills .pill').forEach((p, idx) => p.classList.toggle('active', idx === 0));
      document.querySelectorAll('#countryPills .pill').forEach(p => p.classList.remove('active'));
      render();
    });

    if (LIVE_MODE) {
      const btn = document.getElementById('refreshBtn');
      const statusEl = document.getElementById('refreshStatus');
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        statusEl.textContent = 'Collecte en cours...';
        try {
          const resp = await fetch('/api/refresh', { method: 'POST' });
          if (!resp.ok) throw new Error('HTTP ' + resp.status);
          const info = await resp.json();
          statusEl.textContent = `${info.new_count} nouveau(x) article(s) collecté(s).`;
          window.location.reload();
        } catch (err) {
          statusEl.textContent = 'Erreur lors de la collecte : ' + err.message;
          btn.disabled = false;
        }
      });
    }

    render();
  </script>
</body>
</html>
"""
)


def render_digest_html(
    report: DigestReport,
    tz_name: str = "Europe/Paris",
    live_mode: bool = False,
) -> str:
    """Rend le digest quotidien en page Web HTML interactive (statique ou live)."""
    dt_label = _format_local_time(report.generated_at, tz_name)
    payload = digest_to_dict(report, tz_name=tz_name)
    payload_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    critical_count = sum(1 for c in payload["all_clusters"] if c["is_critical"])  # type: ignore[index]
    return _HTML_TEMPLATE.render(
        report=report,
        dt_label=dt_label,
        payload_json=payload_json,
        critical_count=critical_count,
        live_mode=live_mode,
    )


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
        f"Titre : {lead.title}",
        f"Zone : {countries} | Thème : {topics}",
        f"Sources ({cluster.source_count}) : {', '.join(cluster.sources[:4])}",
        f"Publication : {pub_label}",
        f"Lien : {lead.url}",
    ]
    if lead.summary:
        lines.insert(4, f"Résumé : {lead.summary[:220]}")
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
        header.append(
            f"{idx}. {crit}[{countries}] {lead.title} ({c.source_count} src, {c.score:.0f}/100)\n   {lead.url}"
        )
    chunks.append("\n".join(header))

    for region, clusters in report.by_region.items():
        reg_lines = [f"{region.upper()} :"]
        for c in clusters[:5]:
            lead = c.lead_article
            countries = ", ".join(c.countries[:2]) if c.countries else "Intl"
            crit = "[ALERTE] " if c.is_critical else ""
            reg_lines.append(
                f"• {crit}[{countries}] {lead.title} — {lead.source_name}\n  {lead.url}"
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
