/**
 * Point d'entrée front-end GeoWatch :
 * - Charge les données depuis ./data.json (statique GitHub Pages ou live via `geowatch web`)
 * - Gère les filtres éditoriaux (région, pays, thématique, recherche, alertes, tri)
 * - Gère la copie de liens, l'actualisation en direct et les raccourcis clavier
 */

import {
  renderCountryLinks,
  renderFooterSources,
  renderRegionBlock,
  renderRegionTabs,
  renderTopStoriesLayout,
  renderTopicOptions,
} from './components.js';
import {
  cleanCountryName,
  cleanSourceName,
  formatEditionHeadingDate,
  formatEditionTimestamp,
  pluralize,
} from './format.js';
import { buildCountryCountsForRegion } from './regions.js';
import { escapeHtml } from './sanitize.js';
import { initTheme } from './theme.js';

const state = {
  data: null,
  query: '',
  topic: '',
  region: '',
  country: '',
  criticalOnly: false,
  sortBy: 'importance',
  hideTopInRegions: false,
};

const els = {
  editionDate: document.getElementById('editionDate'),
  editionSummary: document.getElementById('editionSummary'),
  refreshBtn: document.getElementById('refreshBtn'),
  refreshStatus: document.getElementById('refreshStatus'),
  resetFiltersBtn: document.getElementById('resetFiltersBtn'),
  themeDropdown: document.getElementById('themeDropdown'),
  themeToggle: document.getElementById('themeToggle'),
  themeMenu: document.getElementById('themeMenu'),
  searchInput: document.getElementById('searchInput'),
  topicSelect: document.getElementById('topicSelect'),
  sortSelect: document.getElementById('sortSelect'),
  criticalToggle: document.getElementById('criticalToggle'),
  regionTabs: document.getElementById('regionTabs'),
  countryBar: document.getElementById('countryBar'),
  countryList: document.getElementById('countryList'),
  loadError: document.getElementById('loadError'),
  topSectionTitle: document.getElementById('topSectionTitle'),
  resultsCount: document.getElementById('resultsCount'),
  topStoriesContainer: document.getElementById('topStoriesContainer'),
  noResults: document.getElementById('noResults'),
  dedupeToggle: document.getElementById('dedupeToggle'),
  regionsContainer: document.getElementById('regionsContainer'),
  footerSources: document.getElementById('footerSources'),
  footerMeta: document.getElementById('footerMeta'),
};

function buildClusterSearchText(cluster) {
  return [
    cluster.title,
    cluster.original_title,
    cluster.summary,
    cluster.original_summary,
    cluster.lang_label,
    cluster.source_name,
    cleanSourceName(cluster.source_name),
    ...(cluster.countries || []),
    ...(cluster.countries || []).map(cleanCountryName),
    ...(cluster.organizations || []),
    ...(cluster.topics || []),
  ]
    .filter(Boolean)
    .join(' ')
    .toLowerCase();
}

function hasActiveFilter() {
  return Boolean(
    state.query || state.topic || state.region || state.country || state.criticalOnly
  );
}

function matchesCluster(cluster) {
  if (state.criticalOnly && !cluster.is_critical) return false;
  if (
    state.region &&
    cluster.primary_region !== state.region &&
    !(cluster.regions || []).includes(state.region)
  ) {
    return false;
  }
  if (state.country && !(cluster.countries || []).includes(state.country)) {
    return false;
  }
  if (state.topic && !(cluster.topics || []).includes(state.topic)) {
    return false;
  }
  if (state.query) {
    const haystack = cluster._searchText ?? buildClusterSearchText(cluster);
    if (!haystack.includes(state.query)) return false;
  }
  return true;
}

function sortClusters(clusters) {
  const list = [...clusters];
  if (state.sortBy === 'recent') {
    list.sort((a, b) => {
      const ta = a.published_at ? Date.parse(a.published_at) : 0;
      const tb = b.published_at ? Date.parse(b.published_at) : 0;
      return (Number.isNaN(tb) ? 0 : tb) - (Number.isNaN(ta) ? 0 : ta);
    });
  }
  return list;
}

function renderMetadataAndControls() {
  const data = state.data;
  if (!data) return;

  const headingDate = formatEditionHeadingDate(data.generated_at, data.generated_label);
  const shortUpdated = formatEditionTimestamp(data.generated_at, data.generated_label);
  document.title = `GeoWatch — Veille Internationale (${data.generated_label || headingDate})`;

  if (els.editionDate) {
    els.editionDate.textContent = headingDate;
  }

  const allClusters = data.all_clusters || data.top_stories || [];
  const criticalCount = allClusters.filter((c) => c.is_critical).length;
  const countriesCount = Object.keys(data.country_counts || {}).length;

  const alertsPiece =
    criticalCount > 0
      ? `<button type="button" class="summary-alert-link" id="summaryAlertShortcut"><span class="alert-dot" aria-hidden="true"></span>${escapeHtml(pluralize(criticalCount, 'alerte', 'alertes'))}</button>`
      : `<span>aucune alerte critique</span>`;

  if (els.editionSummary) {
    els.editionSummary.innerHTML = [
      `<span><strong>${escapeHtml(pluralize(data.total_clusters ?? allClusters.length, 'sujet', 'sujets'))}</strong> retenus sur ${escapeHtml(pluralize(data.total_articles ?? 0, 'article', 'articles'))}</span>`,
      alertsPiece,
      countriesCount > 0 ? `<span>${escapeHtml(pluralize(countriesCount, 'pays suivi', 'pays suivis'))}</span>` : '',
      shortUpdated ? `<span>Mis à jour le ${escapeHtml(shortUpdated)}</span>` : '',
    ]
      .filter(Boolean)
      .join('<span class="summary-sep" aria-hidden="true">·</span>');
  }

  if (els.refreshBtn) {
    els.refreshBtn.hidden = !data.live_mode;
  }

  if (els.topicSelect) {
    els.topicSelect.innerHTML = renderTopicOptions(data.topic_counts, state.topic);
  }

  const regions = Object.keys(data.by_region || {});
  if (els.regionTabs) {
    els.regionTabs.innerHTML = renderRegionTabs(regions, state.region);
  }

  renderCountriesBar();

  if (els.footerSources) {
    els.footerSources.innerHTML = renderFooterSources(allClusters);
  }
  if (els.footerMeta) {
    const windowHours = data.lookback_hours ? `Fenêtre glissante de ${data.lookback_hours} h` : '';
    const updatedLabel = data.generated_label ? `Dernière collecte : ${data.generated_label}` : '';
    els.footerMeta.textContent = [windowHours, updatedLabel].filter(Boolean).join(' · ');
  }
}

function getActiveCountryCounts() {
  const data = state.data;
  if (!data) return {};
  if (!state.region) {
    return data.country_counts || {};
  }
  const allClusters = data.all_clusters || data.top_stories || [];
  return buildCountryCountsForRegion(allClusters, state.region) || {};
}

function renderCountriesBar() {
  const data = state.data;
  if (!data || !els.countryBar || !els.countryList) return;
  const counts = getActiveCountryCounts();
  const countryEntries = Object.keys(counts);
  if (countryEntries.length > 0) {
    els.countryBar.hidden = false;
    els.countryList.innerHTML = renderCountryLinks(counts, state.country);
  } else {
    els.countryBar.hidden = true;
    els.countryList.innerHTML = '';
  }
}

function renderTopStories(data) {
  const filtered = hasActiveFilter();
  const pool = filtered
    ? data.all_clusters || data.top_stories || []
    : data.top_stories || [];
  const matched = sortClusters(pool.filter(matchesCluster));

  if (els.topSectionTitle) {
    if (state.criticalOnly && !state.query && !state.region && !state.country && !state.topic) {
      els.topSectionTitle.textContent = 'Alertes critiques';
    } else if (filtered) {
      els.topSectionTitle.textContent = 'Résultats de la sélection';
    } else {
      els.topSectionTitle.textContent = 'À la Une';
    }
  }

  if (els.resultsCount) {
    els.resultsCount.textContent = filtered
      ? pluralize(matched.length, 'sujet trouvé', 'sujets trouvés')
      : pluralize(matched.length, 'sujet à la Une', 'sujets à la Une');
  }

  if (matched.length === 0) {
    els.topStoriesContainer.innerHTML = '';
    els.noResults.hidden = false;
  } else {
    els.noResults.hidden = true;
    els.topStoriesContainer.innerHTML = renderTopStoriesLayout(matched, {
      editionIso: data.generated_at || '',
    });
  }
}

function renderRegions(data) {
  const topIds = new Set((data.top_stories || []).map((c) => c.cluster_id));
  const blocks = [];

  for (const [region, clusters] of Object.entries(data.by_region || {})) {
    if (state.region && state.region !== region) continue;
    let matched = clusters.filter(matchesCluster);
    if (state.hideTopInRegions && !hasActiveFilter()) {
      matched = matched.filter((c) => !topIds.has(c.cluster_id));
    }
    matched = sortClusters(matched);
    if (!matched.length) continue;
    blocks.push(
      renderRegionBlock(region, matched, { editionIso: data.generated_at || '' })
    );
  }

  els.regionsContainer.innerHTML =
    blocks.join('') ||
    '<div class="empty-msg">Aucune dépêche régionale ne correspond à ces critères.</div>';
}

function renderContent() {
  const data = state.data;
  if (!data) return;
  renderTopStories(data);
  renderRegions(data);
}

function syncFilterUi() {
  const active = hasActiveFilter();
  if (els.resetFiltersBtn) {
    els.resetFiltersBtn.hidden = !active && state.sortBy === 'importance';
  }

  if (els.criticalToggle) {
    els.criticalToggle.classList.toggle('active', state.criticalOnly);
    els.criticalToggle.setAttribute('aria-pressed', String(state.criticalOnly));
  }

  if (els.regionTabs) {
    els.regionTabs.querySelectorAll('.region-tab').forEach((tab) => {
      const isCurrent = (tab.dataset.region || '') === state.region;
      tab.classList.toggle('active', isCurrent);
      tab.setAttribute('aria-pressed', String(isCurrent));
    });
  }

  if (els.countryList) {
    els.countryList.querySelectorAll('.country-chip').forEach((chip) => {
      const isCurrent = state.country !== '' && chip.dataset.country === state.country;
      chip.classList.toggle('active', isCurrent);
      chip.setAttribute('aria-pressed', String(isCurrent));
    });
  }

  if (els.dedupeToggle) {
    els.dedupeToggle.classList.toggle('active', state.hideTopInRegions);
    els.dedupeToggle.setAttribute('aria-pressed', String(state.hideTopInRegions));
  }
}

function hydrateData(raw) {
  if (!raw || typeof raw !== 'object') {
    throw new Error('Format JSON invalide');
  }
  if (!Array.isArray(raw.clusters)) {
    return raw;
  }

  const enrichedClusters = raw.clusters.map((cluster) => ({
    ...cluster,
    _searchText: buildClusterSearchText(cluster),
  }));
  const byId = new Map(enrichedClusters.map((cluster) => [cluster.cluster_id, cluster]));
  const topStories = (raw.top_story_ids || [])
    .map((id) => byId.get(id))
    .filter(Boolean);
  const byRegion = {};
  for (const [region, ids] of Object.entries(raw.by_region_ids || {})) {
    const resolved = (ids || []).map((id) => byId.get(id)).filter(Boolean);
    if (resolved.length > 0) {
      byRegion[region] = resolved;
    }
  }
  return {
    ...raw,
    all_clusters: enrichedClusters,
    top_stories: topStories,
    by_region: byRegion,
  };
}

async function copyTextToClipboard(text) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const textarea = document.createElement('textarea');
  textarea.value = text;
  textarea.setAttribute('readonly', '');
  textarea.style.position = 'fixed';
  textarea.style.opacity = '0';
  document.body.appendChild(textarea);
  textarea.select();
  document.execCommand('copy');
  document.body.removeChild(textarea);
}

async function loadData() {
  els.loadError.hidden = true;
  try {
    const resp = await fetch(`./data.json?t=${Date.now()}`, { cache: 'no-store' });
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }
    state.data = hydrateData(await resp.json());
    renderMetadataAndControls();
    syncFilterUi();
    renderContent();
  } catch (err) {
    if (els.editionSummary) {
      els.editionSummary.textContent = 'Impossible de charger les données de veille.';
    }
    els.loadError.hidden = false;
    els.loadError.textContent = `Erreur lors du chargement de data.json (${err.message}). En local, lancez le serveur avec « python3 -m geowatch web ».`;
  }
}

function resetAllFilters() {
  state.query = '';
  state.topic = '';
  state.region = '';
  state.country = '';
  state.criticalOnly = false;
  state.sortBy = 'importance';
  if (els.searchInput) els.searchInput.value = '';
  if (els.topicSelect) els.topicSelect.value = '';
  if (els.sortSelect) els.sortSelect.value = 'importance';
  renderCountriesBar();
  syncFilterUi();
  renderContent();
}

function bindEvents() {
  els.searchInput?.addEventListener('input', (event) => {
    state.query = event.target.value.trim().toLowerCase();
    syncFilterUi();
    renderContent();
  });

  els.topicSelect?.addEventListener('change', (event) => {
    state.topic = event.target.value;
    syncFilterUi();
    renderContent();
  });

  els.sortSelect?.addEventListener('change', (event) => {
    state.sortBy = event.target.value === 'recent' ? 'recent' : 'importance';
    syncFilterUi();
    renderContent();
  });

  els.criticalToggle?.addEventListener('click', () => {
    state.criticalOnly = !state.criticalOnly;
    syncFilterUi();
    renderContent();
  });

  els.editionSummary?.addEventListener('click', (event) => {
    const shortcut = event.target.closest('#summaryAlertShortcut');
    if (!shortcut) return;
    state.criticalOnly = !state.criticalOnly;
    syncFilterUi();
    renderContent();
  });

  els.regionTabs?.addEventListener('click', (event) => {
    const tab = event.target.closest('.region-tab');
    if (!tab) return;
    state.region = tab.dataset.region || '';
    if (state.country) {
      const available = getActiveCountryCounts();
      if (!(state.country in available)) {
        state.country = '';
      }
    }
    renderCountriesBar();
    syncFilterUi();
    renderContent();
  });

  els.countryList?.addEventListener('click', (event) => {
    const chip = event.target.closest('.country-chip');
    if (!chip) return;
    const clicked = chip.dataset.country || '';
    state.country = state.country === clicked ? '' : clicked;
    syncFilterUi();
    renderContent();
  });

  els.dedupeToggle?.addEventListener('click', () => {
    state.hideTopInRegions = !state.hideTopInRegions;
    syncFilterUi();
    renderRegions(state.data);
  });

  els.resetFiltersBtn?.addEventListener('click', resetAllFilters);

  // Copie rapide de lien sur les articles et dépêches
  document.addEventListener('click', async (event) => {
    const copyBtn = event.target.closest('.copy-link-btn');
    if (!copyBtn) return;
    const url = copyBtn.dataset.copyUrl;
    if (!url) return;
    try {
      await copyTextToClipboard(url);
      copyBtn.classList.add('is-copied');
      copyBtn.setAttribute('title', 'Lien copié');
      window.setTimeout(() => {
        copyBtn.classList.remove('is-copied');
        copyBtn.setAttribute('title', "Copier le lien de l'article");
      }, 1600);
    } catch {
      // Fallback silencieux si le presse-papiers est restreint
    }
  });

  // Raccourci clavier "/" pour chercher directement
  document.addEventListener('keydown', (event) => {
    if (event.key === '/' && !event.ctrlKey && !event.metaKey && !event.altKey) {
      const tag = (document.activeElement?.tagName || '').toLowerCase();
      if (tag !== 'input' && tag !== 'textarea' && tag !== 'select') {
        event.preventDefault();
        els.searchInput?.focus();
      }
    } else if (event.key === 'Escape' && document.activeElement === els.searchInput && state.query) {
      state.query = '';
      els.searchInput.value = '';
      syncFilterUi();
      renderContent();
    }
  });

  els.refreshBtn?.addEventListener('click', async () => {
    els.refreshBtn.disabled = true;
    els.refreshStatus.textContent = 'Collecte en cours…';
    try {
      const resp = await fetch('/api/refresh', {
        method: 'POST',
        headers: { 'X-GeoWatch-Request': '1' },
      });
      if (resp.status === 429) {
        els.refreshStatus.textContent = 'Une actualisation est déjà en cours…';
        return;
      }
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const info = await resp.json();
      await loadData();
      els.refreshStatus.textContent =
        info.new_count === 0
          ? 'Aucun nouvel article.'
          : `${pluralize(info.new_count, 'nouvel article collecté', 'nouveaux articles collectés')}.`;
    } catch (err) {
      els.refreshStatus.textContent = `Erreur lors de la collecte : ${err.message}`;
    } finally {
      els.refreshBtn.disabled = false;
    }
  });
}

initTheme(els.themeToggle, els.themeMenu, els.themeDropdown);
bindEvents();
loadData();
