/**
 * Utilitaires de mise en forme éditoriale en français :
 * - Accord singulier/pluriel naturel (sans "(s)")
 * - Nettoyage des noms de flux RSS et des libellés de pays
 * - Formatage humain des dates et horaires
 */

const MONTHS_FR = [
  'janvier',
  'février',
  'mars',
  'avril',
  'mai',
  'juin',
  'juillet',
  'août',
  'septembre',
  'octobre',
  'novembre',
  'décembre',
];

const MONTHS_SHORT_FR = [
  'janv.',
  'févr.',
  'mars',
  'avr.',
  'mai',
  'juin',
  'juil.',
  'août',
  'sept.',
  'oct.',
  'nov.',
  'déc.',
];

const DAYS_FR = [
  'Dimanche',
  'Lundi',
  'Mardi',
  'Mercredi',
  'Jeudi',
  'Vendredi',
  'Samedi',
];

const SOURCE_SUFFIX_PATTERNS = [
  /\s+[-–—]\s+(International|Monde|World|Esteri|Mondo|All News|Asia|Europe|Americas|Africa|Middle East|Top Stories|Headlines|Front Page|Breaking News|News)$/i,
];

const COUNTRY_DISPLAY_OVERRIDES = {
  'RDC (Congo-Kinshasa)': 'RD Congo',
  'République démocratique du Congo': 'RD Congo',
  'République centrafricaine': 'Centrafrique',
};

export function pluralize(count, singular, plural) {
  const n = Number(count) || 0;
  return `${n} ${n <= 1 ? singular : plural}`;
}

export function cleanSourceName(rawName) {
  const trimmed = String(rawName ?? '').trim();
  if (!trimmed) return 'Rédaction inconnue';

  for (const pattern of SOURCE_SUFFIX_PATTERNS) {
    if (pattern.test(trimmed)) {
      const cleaned = trimmed.replace(pattern, '').trim();
      if (cleaned) return cleaned;
    }
  }
  return trimmed;
}

export function cleanCountryName(country) {
  const trimmed = String(country ?? '').trim();
  return COUNTRY_DISPLAY_OVERRIDES[trimmed] || trimmed;
}

export function formatCountriesList(countries, limit = 3) {
  const list = (countries || [])
    .slice(0, limit)
    .map(cleanCountryName)
    .filter(Boolean);
  return list.length > 0 ? list.join(' · ') : 'International';
}

function pad2(num) {
  return String(num).padStart(2, '0');
}

function parseIsoDate(isoString) {
  if (!isoString) return null;
  const date = new Date(isoString);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatEditionHeadingDate(isoString, fallbackLabel = '') {
  const date = parseIsoDate(isoString);
  if (!date) return fallbackLabel || 'Édition du jour';
  const dayName = DAYS_FR[date.getDay()];
  const dayNum = date.getDate();
  const dayText = dayNum === 1 ? '1er' : String(dayNum);
  const monthName = MONTHS_FR[date.getMonth()];
  return `${dayName} ${dayText} ${monthName} ${date.getFullYear()}`;
}

export function formatEditionTimestamp(isoString, fallbackLabel = '') {
  const date = parseIsoDate(isoString);
  if (!date) return fallbackLabel || '';
  const dayNum = date.getDate();
  const monthShort = MONTHS_SHORT_FR[date.getMonth()];
  return `${dayNum} ${monthShort} à ${pad2(date.getHours())}h${pad2(date.getMinutes())}`;
}

/**
 * Formate l'heure d'un article de façon naturelle :
 * - Relatif ("il y a 2 h", "il y a 35 min") si l'édition est récente (< 24 h par rapport à maintenant)
 * - Sinon, format presse concis ("26 déc., 14h11" ou "14h11" si même jour que l'édition)
 */
export function formatArticleTime(publishedIso, editionIso, fallbackLabel = '') {
  const pubDate = parseIsoDate(publishedIso);
  if (!pubDate) return fallbackLabel || '';

  const now = new Date();
  const diffMsFromNow = now.getTime() - pubDate.getTime();
  const timeStr = `${pad2(pubDate.getHours())}h${pad2(pubDate.getMinutes())}`;

  if (diffMsFromNow >= 0 && diffMsFromNow < 24 * 60 * 60 * 1000) {
    const diffMin = Math.round(diffMsFromNow / 60000);
    if (diffMin < 2) return "à l'instant";
    if (diffMin < 60) return `il y a ${diffMin} min`;
    const diffHours = Math.round(diffMin / 60);
    if (diffHours < 24) return `il y a ${diffHours} h`;
  }

  const refDate = parseIsoDate(editionIso) || now;
  const sameDay =
    pubDate.getFullYear() === refDate.getFullYear() &&
    pubDate.getMonth() === refDate.getMonth() &&
    pubDate.getDate() === refDate.getDate();

  if (sameDay) {
    return `${timeStr}`;
  }

  const prevDay = new Date(refDate.getFullYear(), refDate.getMonth(), refDate.getDate() - 1);
  const isPrevDay =
    pubDate.getFullYear() === prevDay.getFullYear() &&
    pubDate.getMonth() === prevDay.getMonth() &&
    pubDate.getDate() === prevDay.getDate();

  if (isPrevDay) {
    return `veille, ${timeStr}`;
  }

  return `${pubDate.getDate()} ${MONTHS_SHORT_FR[pubDate.getMonth()]}, ${timeStr}`;
}

export function formatShortClock(publishedIso, fallbackLabel = '') {
  const pubDate = parseIsoDate(publishedIso);
  if (!pubDate) return fallbackLabel || '';
  return `${pad2(pubDate.getHours())}h${pad2(pubDate.getMinutes())}`;
}

export function isClusterTranslated(cluster) {
  if (!cluster) return false;
  const code = (cluster.lang || 'unknown').toLowerCase();
  if (code === 'fr' || code === 'unknown') return false;
  const titleChanged =
    Boolean(cluster.original_title) &&
    Boolean(cluster.title) &&
    cluster.title.trim() !== cluster.original_title.trim();
  const summaryChanged =
    Boolean(cluster.original_summary) &&
    Boolean(cluster.summary) &&
    cluster.summary.trim() !== cluster.original_summary.trim();
  return titleChanged || summaryChanged;
}

/**
 * Retourne la liste dédupliquée des autres rédactions couvrant l'événement
 * (hors rédaction principale déjà affichée).
 */
export function getSecondarySources(cluster, limit = 3) {
  const primaryClean = cleanSourceName(cluster?.source_name).toLowerCase();
  const seen = new Set([primaryClean]);
  const result = [];

  for (const src of (cluster?.sources || []).slice(1)) {
    if (!src || !src.url) continue;
    const clean = cleanSourceName(src.name);
    const key = clean.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    result.push({ name: clean, url: src.url });
    if (result.length >= limit) break;
  }
  return result;
}
