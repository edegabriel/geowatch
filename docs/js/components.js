/**
 * Composants de rendu HTML éditorial pour la Une, le fil régional
 * et les contrôles de navigation.
 */

import { renderLangFlag } from './flags.js';
import {
  cleanCountryName,
  cleanSourceName,
  formatArticleTime,
  formatCountriesList,
  formatShortClock,
  getSecondarySources,
  isClusterTranslated,
  pluralize,
} from './format.js';
import { escapeHtml, sanitizeUrl } from './sanitize.js';
import { buildClusterMailtoHref, COPY_LINK_ICON_SVG, MAIL_ICON_SVG } from './share.js';

function renderTitleHtml(cluster) {
  const safeUrl = sanitizeUrl(cluster.url);
  const safeTitle = escapeHtml(cluster.title);
  return safeUrl
    ? `<a href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer">${safeTitle}</a>`
    : `<span>${safeTitle}</span>`;
}

function renderStoryActions(cluster) {
  const safeUrl = sanitizeUrl(cluster.url);
  const mailtoHref = buildClusterMailtoHref(cluster);
  const copyBtn = safeUrl
    ? `<button type="button" class="icon-action copy-link-btn" data-copy-url="${escapeHtml(safeUrl)}" title="Copier le lien de l'article" aria-label="Copier le lien de « ${escapeHtml(cluster.title)} »">${COPY_LINK_ICON_SVG}</button>`
    : '';
  const mailLink = `<a class="icon-action share-icon-link" href="${escapeHtml(mailtoHref)}" title="Envoyer par e-mail" aria-label="Envoyer « ${escapeHtml(cluster.title)} » par e-mail">${MAIL_ICON_SVG}</a>`;
  return `<div class="story-actions">${copyBtn}${mailLink}</div>`;
}

export function renderStory(cluster, { editionIso = '' } = {}) {
  const countries = formatCountriesList(cluster.countries, 3);
  const primaryTopic = (cluster.topics || [])[0] || '';
  const primarySource = cleanSourceName(cluster.source_name);
  const secondarySources = getSecondarySources(cluster, 3);
  const translated = isClusterTranslated(cluster);
  const flagHtml = renderLangFlag(cluster.lang, cluster.lang_label, cluster.lang_flag, translated);

  const timeDisplay = formatArticleTime(
    cluster.published_at,
    editionIso,
    cluster.published_label
  );
  const fullDateTitle = cluster.published_label || '';

  const alertHtml = cluster.is_critical
    ? '<span class="alert-kicker"><span class="alert-dot" aria-hidden="true"></span>Alerte</span>'
    : '';

  const coverageHtml =
    cluster.source_count > 1
      ? `<span class="coverage-count" title="Événement repris par ${cluster.source_count} rédactions">${pluralize(cluster.source_count, 'rédaction', 'rédactions')}</span>`
      : '';

  const otherLinksHtml = secondarySources
    .map((s) => {
      const safeUrl = sanitizeUrl(s.url);
      if (!safeUrl) return '';
      return `<a href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.name)}</a>`;
    })
    .filter(Boolean)
    .join(', ');

  const summaryHtml = cluster.summary
    ? `<p class="story-summary">${escapeHtml(cluster.summary)}</p>`
    : '';

  const classes = ['story'];
  if (cluster.is_critical) classes.push('is-critical');

  return `
    <article class="${classes.join(' ')}">
      <div class="story-kicker">
        <div class="story-kicker-left">
          ${alertHtml}
          <span class="story-geo">${escapeHtml(countries)}</span>
          ${primaryTopic ? `<span class="sep" aria-hidden="true">·</span><span class="story-topic">${escapeHtml(primaryTopic)}</span>` : ''}
        </div>
        <div class="story-kicker-right">
          ${flagHtml}
          <time class="story-time" datetime="${escapeHtml(cluster.published_at || '')}" title="${escapeHtml(fullDateTitle)}">${escapeHtml(timeDisplay)}</time>
        </div>
      </div>

      <h3 class="story-title">${renderTitleHtml(cluster)}</h3>

      ${summaryHtml}

      <div class="story-footer">
        <div class="story-byline">
          <span class="byline-primary">${escapeHtml(primarySource)}</span>
          ${coverageHtml ? `<span class="sep" aria-hidden="true">·</span>${coverageHtml}` : ''}
          ${otherLinksHtml ? `<span class="byline-also"> — aussi sur ${otherLinksHtml}</span>` : ''}
        </div>
        ${renderStoryActions(cluster)}
      </div>
    </article>
  `;
}

export function renderTopStoriesLayout(clusters, { editionIso = '' } = {}) {
  if (!clusters || clusters.length === 0) return '';

  const cards = clusters
    .map((c) => renderStory(c, { editionIso }))
    .join('');
  return `<div class="stories-grid">${cards}</div>`;
}

export function renderRegionBlock(regionName, clusters, { editionIso = '' } = {}) {
  const itemsHtml = clusters
    .map((cluster) => {
      const countries = formatCountriesList(cluster.countries, 2);
      const primarySource = cleanSourceName(cluster.source_name);
      const translated = isClusterTranslated(cluster);
      const flagHtml = renderLangFlag(cluster.lang, cluster.lang_label, cluster.lang_flag, translated);
      const shortClock = formatShortClock(cluster.published_at, cluster.published_label);
      const fullDateTitle = cluster.published_label || '';
      const alertDot = cluster.is_critical
        ? '<span class="alert-dot" title="Alerte critique" aria-label="Alerte critique"></span>'
        : '';
      const multiSource =
        cluster.source_count > 1
          ? ` <span class="wire-multi">· ${pluralize(cluster.source_count, 'rédaction', 'rédactions')}</span>`
          : '';

      return `
        <li class="wire-item ${cluster.is_critical ? 'is-critical' : ''}">
          <time class="wire-time" datetime="${escapeHtml(cluster.published_at || '')}" title="${escapeHtml(fullDateTitle)}">${escapeHtml(shortClock)}</time>
          <div class="wire-body">
            <div class="wire-meta">
              ${alertDot}
              <span class="wire-geo">${escapeHtml(countries)}</span>
              ${flagHtml}
            </div>
            <div class="wire-headline">${renderTitleHtml(cluster)}</div>
            <div class="wire-source">${escapeHtml(primarySource)}${multiSource}</div>
          </div>
          ${renderStoryActions(cluster)}
        </li>
      `;
    })
    .join('');

  return `
    <section class="region-block">
      <div class="region-header">
        <h3>${escapeHtml(regionName)}</h3>
        <span class="region-count">${pluralize(clusters.length, 'dépêche', 'dépêches')}</span>
      </div>
      <ul class="wire-list">${itemsHtml}</ul>
    </section>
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

export function renderRegionTabs(regions, activeRegion) {
  const tabs = [
    `<button type="button" class="region-tab ${activeRegion === '' ? 'active' : ''}" data-region="" aria-pressed="${activeRegion === ''}">Toutes les régions</button>`,
  ];
  for (const region of regions) {
    const isActive = activeRegion === region;
    tabs.push(
      `<button type="button" class="region-tab ${isActive ? 'active' : ''}" data-region="${escapeHtml(region)}" aria-pressed="${isActive}">${escapeHtml(region)}</button>`
    );
  }
  return tabs.join('');
}

export function renderCountryLinks(countryCounts, activeCountry) {
  const entries = Object.entries(countryCounts || {});
  if (entries.length === 0) return '';

  return entries
    .map(([country, count]) => {
      const isActive = activeCountry === country;
      const label = cleanCountryName(country);
      return `<button type="button" class="country-chip ${isActive ? 'active' : ''}" data-country="${escapeHtml(country)}" aria-pressed="${isActive}">${escapeHtml(label)} <span class="chip-count">${count}</span></button>`;
    })
    .join('');
}

export function renderFooterSources(clusters) {
  const unique = new Set();
  for (const cluster of clusters || []) {
    if (cluster.source_name) {
      unique.add(cleanSourceName(cluster.source_name));
    }
    for (const src of cluster.sources || []) {
      if (src?.name) {
        unique.add(cleanSourceName(src.name));
      }
    }
  }
  return Array.from(unique)
    .sort((a, b) => a.localeCompare(b, 'fr'))
    .map((name) => `<span class="footer-source-item">${escapeHtml(name)}</span>`)
    .join('');
}
