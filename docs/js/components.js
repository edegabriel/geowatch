/**
 * Composants de rendu HTML pur pour les cartes d'événements, filtres et sections régionales.
 */

import { escapeHtml, renderLangFlag, sanitizeUrl } from './flags.js';
import { buildClusterMailtoHref, MAIL_ICON_SVG } from './share.js';

export function renderCard(cluster) {
  const countries = (cluster.countries || []).slice(0, 4).join(', ') || 'International';
  const topics = (cluster.topics || []).slice(0, 2).join(', ');
  const safeMainUrl = sanitizeUrl(cluster.url);
  const mailtoHref = buildClusterMailtoHref(cluster);
  const otherLinks = (cluster.sources || [])
    .slice(1, 4)
    .map((s) => {
      const safeUrl = sanitizeUrl(s.url);
      if (!safeUrl) return '';
      return `<a href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.name)}</a>`;
    })
    .filter(Boolean)
    .join('');

  const flagHtml = renderLangFlag(cluster.lang, cluster.lang_label, cluster.lang_flag);
  const summaryHtml = cluster.summary
    ? `<p class="summary">${escapeHtml(cluster.summary)}</p>`
    : '';
  const titleHtml = safeMainUrl
    ? `<a href="${escapeHtml(safeMainUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(cluster.title)}</a>`
    : `<span>${escapeHtml(cluster.title)}</span>`;

  return `
    <article class="card ${cluster.is_critical ? 'critical' : ''}">
      <div class="card-top">
        <div class="card-badges">
          ${cluster.is_critical ? '<span class="badge badge-crit">ALERTE CRITIQUE</span>' : ''}
        </div>
        <div class="card-top-right">
          <span class="badge badge-src">${cluster.source_count} source(s) · ${escapeHtml(cluster.published_label)}</span>
          ${flagHtml}
        </div>
      </div>
      <div class="card-title">
        ${titleHtml}
      </div>
      <div class="card-tags">
        <strong>${escapeHtml(countries)}</strong>${topics ? ` · <span class="tag-topic">${escapeHtml(topics)}</span>` : ''}
      </div>
      ${summaryHtml}
      <div class="sources-links">
        <div class="sources-text">
          <span>Principal : <strong>${escapeHtml(cluster.source_name)}</strong></span>
          ${otherLinks ? ` · Aussi sur : ${otherLinks}` : ''}
        </div>
        <a
          class="share-link"
          href="${escapeHtml(mailtoHref)}"
          title="Partager par e-mail"
          aria-label="Partager « ${escapeHtml(cluster.title)} » par e-mail"
        >${MAIL_ICON_SVG}<span>Partager</span></a>
      </div>
    </article>
  `;
}

export function renderRegionBlock(regionName, clusters) {
  const itemsHtml = clusters
    .map((cluster) => {
      const countries = (cluster.countries || []).slice(0, 3).join(', ') || 'International';
      const critBadge = cluster.is_critical
        ? '<span class="badge badge-crit">ALERTE</span> '
        : '';
      const safeUrl = sanitizeUrl(cluster.url);
      const mailtoHref = buildClusterMailtoHref(cluster);
      const titleHtml = safeUrl
        ? `<a href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(cluster.title)}</a>`
        : `<span>${escapeHtml(cluster.title)}</span>`;
      return `
        <li class="region-item ${cluster.is_critical ? 'critical' : ''}">
          <div class="region-item-content">
            ${critBadge}<strong>[${escapeHtml(countries)}]</strong>
            ${titleHtml}
            <span class="subtitle">— ${escapeHtml(cluster.source_name)} (score ${Math.round(cluster.score)})</span>
          </div>
          <a
            class="share-icon-link"
            href="${escapeHtml(mailtoHref)}"
            title="Partager par e-mail"
            aria-label="Partager « ${escapeHtml(cluster.title)} » par e-mail"
          >${MAIL_ICON_SVG}</a>
        </li>
      `;
    })
    .join('');

  return `
    <div class="region-block">
      <h3>${escapeHtml(regionName)}</h3>
      <ul class="region-list">${itemsHtml}</ul>
    </div>
  `;
}

export function renderTopicOptions(topicCounts, selectedTopic) {
  const options = ['<option value="">Toutes les thématiques</option>'];
  for (const [topic, count] of Object.entries(topicCounts || {})) {
    const selected = topic === selectedTopic ? ' selected' : '';
    options.push(
      `<option value="${escapeHtml(topic)}"${selected}>${escapeHtml(topic)} (${count})</option>`
    );
  }
  return options.join('');
}

export function renderRegionPills(regions, activeRegion) {
  const pills = [
    `<button type="button" class="pill ${activeRegion === '' ? 'active' : ''}" data-region="">Toutes régions</button>`,
  ];
  for (const region of regions) {
    const isActive = activeRegion === region ? 'active' : '';
    pills.push(
      `<button type="button" class="pill ${isActive}" data-region="${escapeHtml(region)}">${escapeHtml(region)}</button>`
    );
  }
  return pills.join('');
}

export function renderCountryPills(countryCounts, activeCountry) {
  return Object.entries(countryCounts || {})
    .map(([country, count]) => {
      const isActive = activeCountry === country ? 'active' : '';
      return `<button type="button" class="pill ${isActive}" data-country="${escapeHtml(country)}">${escapeHtml(country)} (${count})</button>`;
    })
    .join('');
}
