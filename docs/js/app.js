/**
 * Point d'entrée front-end GeoWatch :
 * - Charge les données depuis ./data.json (statique GitHub Pages ou live via `geowatch web`)
 * - Gère les filtres (recherche, thématique, région, pays, alertes critiques)
 * - Gère l'actualisation en direct lorsque le serveur local est actif
 */

import {
  renderCard,
  renderCountryPills,
  renderRegionBlock,
  renderRegionPills,
  renderTopicOptions,
} from './components.js';
import { escapeHtml } from './flags.js';
import { buildDigestMailtoHref } from './share.js';
import { initTheme } from './theme.js';

const state = {
  data: null,
  query: '',
  topic: '',
  region: '',
  country: '',
  criticalOnly: false,
};

const els = {
  metaSubtitle: document.getElementById('metaSubtitle'),
  refreshBtn: document.getElementById('refreshBtn'),
  refreshStatus: document.getElementById('refreshStatus'),
  shareDigestBtn: document.getElementById('shareDigestBtn'),
  resetFiltersBtn: document.getElementById('resetFiltersBtn'),
  themeDropdown: document.getElementById('themeDropdown'),
  themeToggle: document.getElementById('themeToggle'),
  themeMenu: document.getElementById('themeMenu'),
  kpiArticles: document.getElementById('kpiArticles'),
  kpiClusters: document.getElementById('kpiClusters'),
  kpiCritical: document.getElementById('kpiCritical'),
  kpiCountries: document.getElementById('kpiCountries'),
  searchInput: document.getElementById('searchInput'),
  topicSelect: document.getElementById('topicSelect'),
  criticalToggle: document.getElementById('criticalToggle'),
  regionPills: document.getElementById('regionPills'),
  countryPills: document.getElementById('countryPills'),
  loadError: document.getElementById('loadError'),
  resultsCount: document.getElementById('resultsCount'),
  topStoriesGrid: document.getElementById('topStoriesGrid'),
  noResults: document.getElementById('noResults'),
  regionsContainer: document.getElementById('regionsContainer'),
};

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
    const haystack = [
      cluster.title,
      cluster.original_title,
      cluster.summary,
      cluster.original_summary,
      cluster.lang_label,
      cluster.source_name,
      ...(cluster.countries || []),
      ...(cluster.organizations || []),
      ...(cluster.topics || []),
    ]
      .join(' ')
      .toLowerCase();
    if (!haystack.includes(state.query)) return false;
  }
  return true;
}

function renderMetadataAndControls() {
  const data = state.data;
  if (!data) return;

  document.title = `GeoWatch — Veille Internationale (${data.generated_label || ''})`;
  els.metaSubtitle.innerHTML = `Mise à jour : <strong>${escapeHtml(data.generated_label)}</strong> · Fenêtre : ${escapeHtml(data.lookback_hours)}h`;

  const allClusters = data.all_clusters || data.top_stories || [];
  const criticalCount = allClusters.filter((c) => c.is_critical).length;

  els.kpiArticles.textContent = String(data.total_articles ?? 0);
  els.kpiClusters.textContent = String(data.total_clusters ?? 0);
  els.kpiCritical.textContent = String(criticalCount);
  els.kpiCountries.textContent = String(Object.keys(data.country_counts || {}).length);

  els.refreshBtn.hidden = !data.live_mode;

  els.topicSelect.innerHTML = renderTopicOptions(data.topic_counts, state.topic);

  const regions = Object.keys(data.by_region || {});
  els.regionPills.innerHTML = renderRegionPills(regions, state.region);

  const countryEntries = Object.keys(data.country_counts || {});
  if (countryEntries.length > 0) {
    els.countryPills.hidden = false;
    els.countryPills.innerHTML = renderCountryPills(data.country_counts, state.country);
  } else {
    els.countryPills.hidden = true;
    els.countryPills.innerHTML = '';
  }
}

function renderContent() {
  const data = state.data;
  if (!data) return;

  const hasActiveFilter = Boolean(
    state.query || state.topic || state.region || state.country || state.criticalOnly
  );
  const pool = hasActiveFilter
    ? data.all_clusters || data.top_stories || []
    : data.top_stories || [];
  const filteredTop = pool.filter(matchesCluster);

  els.resultsCount.textContent = hasActiveFilter
    ? `${filteredTop.length} résultat(s)`
    : `${filteredTop.length} événement(s) à la Une`;

  if (filteredTop.length === 0) {
    els.topStoriesGrid.innerHTML = '';
    els.noResults.hidden = false;
  } else {
    els.noResults.hidden = true;
    els.topStoriesGrid.innerHTML = filteredTop.map(renderCard).join('');
  }

  if (els.shareDigestBtn) {
    if (filteredTop.length === 0) {
      els.shareDigestBtn.hidden = true;
    } else {
      const filterParts = [];
      if (state.region) filterParts.push(state.region);
      if (state.country) filterParts.push(state.country);
      if (state.topic) filterParts.push(state.topic);
      if (state.criticalOnly) filterParts.push('Alertes critiques');
      if (state.query) filterParts.push(`« ${state.query} »`);
      els.shareDigestBtn.href = buildDigestMailtoHref(filteredTop, {
        generatedLabel: data.generated_label || '',
        filtersLabel: filterParts.join(' · '),
        pageUrl: typeof window !== 'undefined' && window.location ? window.location.href : '',
      });
      els.shareDigestBtn.hidden = false;
    }
  }

  const blocks = [];
  for (const [region, clusters] of Object.entries(data.by_region || {})) {
    if (state.region && state.region !== region) continue;
    const matched = clusters.filter(matchesCluster);
    if (!matched.length) continue;
    blocks.push(renderRegionBlock(region, matched));
  }

  els.regionsContainer.innerHTML =
    blocks.join('') ||
    '<div class="empty-msg">Aucune actualité régionale pour ces filtres.</div>';
}

function syncFilterUi() {
  els.criticalToggle.classList.toggle('active', state.criticalOnly);
  els.criticalToggle.setAttribute('aria-pressed', String(state.criticalOnly));

  els.regionPills.querySelectorAll('.pill').forEach((pill) => {
    pill.classList.toggle('active', (pill.dataset.region || '') === state.region);
  });

  els.countryPills.querySelectorAll('.pill').forEach((pill) => {
    pill.classList.toggle(
      'active',
      state.country !== '' && pill.dataset.country === state.country
    );
  });
}

function hydrateData(raw) {
  if (!Array.isArray(raw.clusters)) {
    return raw;
  }
  const byId = new Map(raw.clusters.map((cluster) => [cluster.cluster_id, cluster]));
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
    all_clusters: raw.clusters,
    top_stories: topStories,
    by_region: byRegion,
  };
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
    els.metaSubtitle.textContent = 'Impossible de charger les données de veille.';
    els.loadError.hidden = false;
    els.loadError.textContent = `Erreur lors du chargement de data.json (${err.message}). En local, lancez le serveur avec « python3 -m geowatch web ».`;
  }
}

function bindEvents() {
  els.searchInput.addEventListener('input', (event) => {
    state.query = event.target.value.trim().toLowerCase();
    renderContent();
  });

  els.topicSelect.addEventListener('change', (event) => {
    state.topic = event.target.value;
    renderContent();
  });

  els.criticalToggle.addEventListener('click', () => {
    state.criticalOnly = !state.criticalOnly;
    syncFilterUi();
    renderContent();
  });

  els.regionPills.addEventListener('click', (event) => {
    const pill = event.target.closest('.pill');
    if (!pill) return;
    state.region = pill.dataset.region || '';
    syncFilterUi();
    renderContent();
  });

  els.countryPills.addEventListener('click', (event) => {
    const pill = event.target.closest('.pill');
    if (!pill) return;
    const clicked = pill.dataset.country || '';
    state.country = state.country === clicked ? '' : clicked;
    syncFilterUi();
    renderContent();
  });

  els.resetFiltersBtn.addEventListener('click', () => {
    state.query = '';
    state.topic = '';
    state.region = '';
    state.country = '';
    state.criticalOnly = false;
    els.searchInput.value = '';
    els.topicSelect.value = '';
    syncFilterUi();
    renderContent();
  });

  els.refreshBtn.addEventListener('click', async () => {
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
      els.refreshStatus.textContent = `${info.new_count} nouveau(x) article(s) collecté(s).`;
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
