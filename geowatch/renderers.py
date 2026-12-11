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
        parts.append("🌍 " + ", ".join(cluster.countries[:4]))
    elif cluster.organizations:
        parts.append("🏛️ " + ", ".join(cluster.organizations[:3]))
    else:
        parts.append("🌐 Monde")
    if cluster.topics:
        parts.append("🏷️ " + ", ".join(cluster.topics[:2]))
    return " | ".join(parts)


def render_digest_markdown(report: DigestReport, tz_name: str = "Europe/Paris") -> str:
    """Rend le digest quotidien au format Markdown."""
    dt_label = _format_local_time(report.generated_at, tz_name)
    lines: list[str] = [
        f"# 🌍 Veille Internationale & Actualités Mondiales",
        f"*Généré le {dt_label} — Fenêtre : {report.lookback_hours}h — {report.total_articles} articles analysés ({report.total_clusters} événements retenus)*",
        "",
    ]

    if report.country_counts:
        top_countries = ", ".join(f"**{c}** ({n})" for c, n in list(report.country_counts.items())[:10])
        lines.append(f"**Pays les plus actifs :** {top_countries}")
        lines.append("")

    if report.topic_counts:
        top_topics = ", ".join(f"{t} ({n})" for t, n in list(report.topic_counts.items())[:6])
        lines.append(f"**Thématiques dominantes :** {top_topics}")
        lines.append("")

    lines.append("## 🔥 À la Une mondiale")
    lines.append("")
    if not report.top_stories:
        lines.append("_Aucun événement majeur détecté sur cette période._")
        lines.append("")
    else:
        for idx, cluster in enumerate(report.top_stories, start=1):
            lead = cluster.lead_article
            crit_badge = " 🚨 **[ALERTE CRITIQUE]**" if cluster.is_critical else ""
            lines.append(
                f"### {idx}. [{lead.title}]({lead.url}){crit_badge}"
            )
            lines.append(
                f"- **Score :** {cluster.score:.0f}/100 ({cluster.source_count} source(s) : {', '.join(cluster.sources[:4])})"
            )
            lines.append(f"- **Contexte :** {_cluster_tags_text(cluster)}")
            if lead.summary:
                lines.append(f"- **Résumé :** {lead.summary}")
            if len(cluster.articles) > 1:
                others = [
                    f"[{a.source_name}]({a.url})"
                    for a in cluster.articles[1:4]
                ]
                lines.append(f"- **Autres sources :** {' · '.join(others)}")
            lines.append("")

    lines.append("## 🗺️ Tour du monde par région")
    lines.append("")
    for region, clusters in report.by_region.items():
        lines.append(f"### {region}")
        lines.append("")
        for cluster in clusters:
            lead = cluster.lead_article
            countries = ", ".join(cluster.countries[:3]) if cluster.countries else "International"
            crit = "🚨 " if cluster.is_critical else ""
            lines.append(
                f"- {crit}**[{countries}]** [{lead.title}]({lead.url}) — *{lead.source_name}* (score {cluster.score:.0f}, {cluster.source_count} src)"
            )
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def cluster_to_dict(cluster: NewsCluster, tz_name: str = "Europe/Paris") -> dict[str, object]:
    """Sérialise un NewsCluster pour l'API JSON et le dashboard Web."""
    lead = cluster.lead_article
    return {
        "cluster_id": cluster.cluster_id,
        "title": lead.title,
        "url": lead.url,
        "summary": lead.summary,
        "source_name": lead.source_name,
        "sources": [{"name": a.source_name, "url": a.url} for a in cluster.articles[:6]],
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


def digest_to_dict(report: DigestReport, tz_name: str = "Europe/Paris") -> dict[str, object]:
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
        "all_clusters": [cluster_to_dict(c, tz_name) for c in all_clusters_map.values()],
    }


_HTML_TEMPLATE = Template(
    """<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>GeoWatch — Veille Internationale ({{ dt_label }})</title>
  <style>
    :root {
      --bg: #0b1120;
      --surface: #111827;
      --surface-2: #1e293b;
      --border: #293548;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #3b82f6;
      --accent-soft: rgba(59, 130, 246, 0.16);
      --danger: #ef4444;
      --danger-soft: rgba(239, 68, 68, 0.14);
      --success: #10b981;
    }
    * { box-sizing: border-box; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--bg);
      color: var(--text);
      margin: 0;
      padding: 24px 16px 48px;
      line-height: 1.55;
    }
    .container { max-width: 1120px; margin: 0 auto; }
    header.hero {
      background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 24px 28px;
      margin-bottom: 20px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
    }
    h1 { margin: 0 0 6px; font-size: 1.7rem; letter-spacing: -0.02em; }
    .subtitle { color: var(--muted); font-size: 0.92rem; }
    .hero-actions { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
    .btn {
      background: var(--accent);
      color: #fff;
      border: none;
      border-radius: 10px;
      padding: 10px 16px;
      font-weight: 600;
      font-size: 0.9rem;
      cursor: pointer;
      transition: opacity 0.15s ease;
    }
    .btn:hover { opacity: 0.9; }
    .btn:disabled { opacity: 0.55; cursor: wait; }
    .btn-ghost {
      background: var(--surface-2);
      color: var(--text);
      border: 1px solid var(--border);
    }
    .kpis {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
      gap: 12px;
      margin-bottom: 20px;
    }
    .kpi {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px 16px;
    }
    .kpi-value { font-size: 1.45rem; font-weight: 700; }
    .kpi-label { font-size: 0.8rem; color: var(--muted); }
    .controls {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
      margin-bottom: 20px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .control-row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    .input, .select {
      background: var(--surface-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 9px;
      padding: 9px 12px;
      font-size: 0.9rem;
    }
    .input { flex: 1 1 240px; }
    .pills { display: flex; flex-wrap: wrap; gap: 7px; }
    .pill {
      background: var(--surface-2);
      color: var(--muted);
      border: 1px solid var(--border);
      padding: 5px 11px;
      border-radius: 999px;
      font-size: 0.8rem;
      font-weight: 600;
      cursor: pointer;
      user-select: none;
    }
    .pill.active, .pill:hover {
      background: var(--accent-soft);
      color: #93c5fd;
      border-color: var(--accent);
    }
    h2 {
      font-size: 1.25rem;
      margin: 26px 0 14px;
      border-left: 4px solid var(--accent);
      padding-left: 10px;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(330px, 1fr));
      gap: 14px;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px 18px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .card.critical {
      border-left: 4px solid var(--danger);
      background: linear-gradient(180deg, var(--danger-soft) 0%, var(--surface) 60%);
    }
    .card-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
    .badge { font-size: 0.75rem; font-weight: 700; padding: 3px 8px; border-radius: 6px; }
    .badge-score { background: var(--accent-soft); color: #93c5fd; }
    .badge-crit { background: var(--danger); color: #fff; }
    .badge-src { background: var(--surface-2); color: var(--muted); }
    .card-title { font-size: 1.02rem; font-weight: 700; margin: 2px 0; }
    .card-title a { color: var(--text); text-decoration: none; }
    .card-title a:hover { color: #60a5fa; text-decoration: underline; }
    .card-tags { font-size: 0.82rem; color: #cbd5e1; }
    .summary { font-size: 0.88rem; color: var(--muted); margin: 0; }
    .sources-links { font-size: 0.78rem; color: var(--muted); margin-top: auto; padding-top: 6px; border-top: 1px solid var(--border); }
    .sources-links a { color: #93c5fd; text-decoration: none; margin-right: 8px; }
    .sources-links a:hover { text-decoration: underline; }
    .region-block { margin-bottom: 24px; }
    .region-block h3 { color: #cbd5e1; margin: 0 0 10px; font-size: 1.05rem; }
    .region-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 8px; }
    .region-item {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 11px 14px;
      font-size: 0.92rem;
    }
    .region-item a { color: #93c5fd; text-decoration: none; font-weight: 600; }
    .region-item a:hover { text-decoration: underline; }
    .empty-msg { color: var(--muted); font-style: italic; padding: 18px 0; }
    .status-toast { font-size: 0.85rem; color: var(--success); }
    @media (max-width: 640px) { .grid { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <div class="container">
    <header class="hero">
      <div>
        <h1>🌍 GeoWatch — Veille Internationale</h1>
        <div class="subtitle">
          Mise à jour : <strong>{{ dt_label }}</strong> · Fenêtre : {{ report.lookback_hours }}h
        </div>
      </div>
      <div class="hero-actions">
        {% if live_mode %}
        <button id="refreshBtn" class="btn" type="button">🔄 Actualiser la veille</button>
        <span id="refreshStatus" class="status-toast"></span>
        {% endif %}
        <button id="resetFiltersBtn" class="btn btn-ghost" type="button">Réinitialiser les filtres</button>
      </div>
    </header>

    <section class="kpis">
      <div class="kpi"><div class="kpi-value">{{ report.total_articles }}</div><div class="kpi-label">Articles analysés</div></div>
      <div class="kpi"><div class="kpi-value">{{ report.total_clusters }}</div><div class="kpi-label">Événements retenus</div></div>
      <div class="kpi"><div class="kpi-value" id="criticalCount">{{ critical_count }}</div><div class="kpi-label">Alertes critiques</div></div>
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
        <label class="pill" id="criticalToggle">
          <input type="checkbox" id="criticalOnly" style="display:none" /> 🚨 Alertes critiques uniquement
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
        <span class="pill" data-country="{{ country }}">🌍 {{ country }} ({{ count }})</span>
        {% endfor %}
      </div>
      {% endif %}
    </section>

    <h2>🔥 À la Une mondiale</h2>
    <div id="topStoriesGrid" class="grid"></div>
    <div id="noResults" class="empty-msg" style="display:none;">Aucun événement ne correspond à vos filtres.</div>

    <h2>🗺️ Tour du monde par région</h2>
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
            <div>
              <span class="badge badge-score">${Math.round(c.score)}/100</span>
              ${c.is_critical ? '<span class="badge badge-crit">ALERTE</span>' : ''}
            </div>
            <span class="badge badge-src">${c.source_count} source(s) · ${escapeHtml(c.published_label)}</span>
          </div>
          <div class="card-title"><a href="${escapeHtml(c.url)}" target="_blank" rel="noopener">${escapeHtml(c.title)}</a></div>
          <div class="card-tags">🌍 ${escapeHtml(countries)}${topics ? ' · 🏷️ ' + escapeHtml(topics) : ''}</div>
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
          return `<li class="region-item">${c.is_critical ? '🚨 ' : ''}<strong>[${escapeHtml(countries)}]</strong> <a href="${escapeHtml(c.url)}" target="_blank" rel="noopener">${escapeHtml(c.title)}</a> <span class="subtitle">— ${escapeHtml(c.source_name)} (score ${Math.round(c.score)})</span></li>`;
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
    # Échappe </script> pour prévenir toute fermeture anticipée dans le script embarqué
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
    countries = ", ".join(cluster.countries[:4]) if cluster.countries else "International"
    topics = ", ".join(cluster.topics[:2]) if cluster.topics else "Actualité majeure"
    lines = [
        f"🚨 ALERTE VEILLE INTERNATIONALE ({cluster.score:.0f}/100)",
        f"📌 {lead.title}",
        f"🌍 {countries} | 🏷️ {topics}",
        f"📰 {cluster.source_count} source(s) : {', '.join(cluster.sources[:4])}",
        f"🕒 {pub_label}",
        f"🔗 {lead.url}",
    ]
    if lead.summary:
        lines.insert(4, f"📝 {lead.summary[:220]}")
    return "\n".join(lines)


def render_digest_chat_summary(report: DigestReport, tz_name: str = "Europe/Paris") -> list[str]:
    """Découpe le digest en messages concis adaptés à Telegram / Discord."""
    dt_label = _format_local_time(report.generated_at, tz_name)
    chunks: list[str] = []

    header = [
        f"🌍 DIGEST VEILLE INTERNATIONALE — {dt_label}",
        f"📊 {report.total_articles} articles analysés → {report.total_clusters} événements",
        "",
        "🔥 À LA UNE MONDIALE :",
    ]
    for idx, c in enumerate(report.top_stories[:8], start=1):
        lead = c.lead_article
        countries = ", ".join(c.countries[:3]) if c.countries else "Monde"
        crit = "🚨 " if c.is_critical else ""
        header.append(f"{idx}. {crit}[{countries}] {lead.title} ({c.source_count} src, {c.score:.0f}/100)\n   {lead.url}")
    chunks.append("\n".join(header))

    for region, clusters in report.by_region.items():
        reg_lines = [f"🗺️ {region.upper()} :"]
        for c in clusters[:5]:
            lead = c.lead_article
            countries = ", ".join(c.countries[:2]) if c.countries else "Intl"
            reg_lines.append(f"• [{countries}] {lead.title} — {lead.source_name}\n  {lead.url}")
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
