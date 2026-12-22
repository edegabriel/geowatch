/**
 * Génération sécurisée de liens `mailto:` pour partager un événement ou la veille affichée.
 * - N'inclut que des URLs validées (`http:` / `https:`)
 * - Respecte la limite pratique de longueur des URIs `mailto:` (~1800 caractères)
 */

import { sanitizeUrl } from './flags.js';

export const MAX_MAILTO_LENGTH = 1800;

export const MAIL_ICON_SVG = `
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
       stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <rect x="2" y="4" width="20" height="16" rx="2"></rect>
    <path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"></path>
  </svg>
`;

function truncateText(text, maxChars) {
  const cleaned = String(text ?? '').trim();
  if (cleaned.length <= maxChars) return cleaned;
  return `${cleaned.slice(0, Math.max(0, maxChars - 1)).trimEnd()}…`;
}

export function buildMailtoHref(subject, body, maxLength = MAX_MAILTO_LENGTH) {
  const cleanSubject = truncateText(String(subject ?? '').replace(/[\r\n]+/g, ' '), 140);
  const prefix = `mailto:?subject=${encodeURIComponent(cleanSubject)}&body=`;
  const rawBody = String(body ?? '').replace(/\r?\n/g, '\r\n');
  const full = prefix + encodeURIComponent(rawBody);
  if (full.length <= maxLength) {
    return full;
  }

  const budget = Math.max(0, maxLength - prefix.length);
  const ellipsisEncoded = encodeURIComponent('…');
  if (budget <= ellipsisEncoded.length) {
    return prefix;
  }

  // Recherche binaire pour tronquer proprement sans dépasser la taille encodée max.
  let lo = 0;
  let hi = rawBody.length;
  while (lo < hi) {
    const mid = Math.ceil((lo + hi) / 2);
    const candidate = encodeURIComponent(rawBody.slice(0, mid).trimEnd()) + ellipsisEncoded;
    if (candidate.length <= budget) {
      lo = mid;
    } else {
      hi = mid - 1;
    }
  }

  let cut = rawBody.slice(0, lo);
  // Évite de couper au milieu d'une paire de substitution UTF-16 (ex: emoji).
  if (cut.length > 0) {
    const lastCode = cut.charCodeAt(cut.length - 1);
    if (lastCode >= 0xd800 && lastCode <= 0xdbff) {
      cut = cut.slice(0, -1);
    }
  }
  return prefix + encodeURIComponent(cut.trimEnd()) + ellipsisEncoded;
}

export function buildClusterMailtoHref(cluster) {
  const title = (cluster && cluster.title) || 'Actualité internationale';
  const critTag = cluster && cluster.is_critical ? ' [ALERTE]' : '';
  const subject = `[GeoWatch]${critTag} ${title}`;

  const countries = ((cluster && cluster.countries) || []).slice(0, 4).join(', ') || 'International';
  const topics = ((cluster && cluster.topics) || []).slice(0, 2).join(', ');
  const safeMainUrl = sanitizeUrl(cluster && cluster.url);
  const otherUrls = ((cluster && cluster.sources) || [])
    .slice(1, 4)
    .map((s) => {
      const url = sanitizeUrl(s && s.url);
      return url ? `- ${s.name || 'Source'} : ${url}` : '';
    })
    .filter(Boolean);

  const lines = [title, ''];
  lines.push(`Zone : ${countries}${topics ? ` | Thème : ${topics}` : ''}`);
  if (cluster && cluster.source_name) {
    const pub = cluster.published_label ? ` (${cluster.published_label})` : '';
    lines.push(`Source : ${cluster.source_name}${pub}`);
  }
  if (cluster && cluster.summary) {
    lines.push('', truncateText(cluster.summary, 360));
  }
  if (safeMainUrl) {
    lines.push('', `Lire l'article : ${safeMainUrl}`);
  }
  if (otherUrls.length > 0) {
    lines.push('', 'Autres sources :', ...otherUrls);
  }
  lines.push('', '— Partagé via GeoWatch');

  return buildMailtoHref(subject, lines.join('\n'));
}

export function buildDigestMailtoHref(clusters, options = {}) {
  const { generatedLabel = '', filtersLabel = '', pageUrl = '' } = options;
  const items = Array.isArray(clusters) ? clusters : [];

  const subjectParts = ['GeoWatch — Veille Internationale'];
  if (filtersLabel) subjectParts.push(`(${filtersLabel})`);
  else if (generatedLabel) subjectParts.push(`(${generatedLabel})`);
  const subject = subjectParts.join(' ');

  const headerLines = ['GeoWatch — Veille Internationale'];
  if (generatedLabel) headerLines.push(`Mise à jour : ${generatedLabel}`);
  if (filtersLabel) headerLines.push(`Filtres : ${filtersLabel}`);
  headerLines.push('');

  const safePageUrl = sanitizeUrl(pageUrl);
  const footer = safePageUrl ? `\nConsulter la veille : ${safePageUrl}` : '';

  const selectedLines = [];
  let included = 0;
  for (let i = 0; i < items.length; i += 1) {
    const c = items[i];
    const crit = c.is_critical ? '[ALERTE] ' : '';
    const url = sanitizeUrl(c.url);
    const entryLines = [`${i + 1}. ${crit}${truncateText(c.title || '', 120)}`];
    const sourceInfo = c.source_name ? `   ${c.source_name}` : '';
    if (sourceInfo && url) {
      entryLines.push(`${sourceInfo} — ${url}`);
    } else if (url) {
      entryLines.push(`   ${url}`);
    } else if (sourceInfo) {
      entryLines.push(sourceInfo);
    }

    const remainingAfter = items.length - (i + 1);
    const moreNotice =
      remainingAfter > 0
        ? `\n… et ${remainingAfter} autre(s) événement(s) sur GeoWatch.`
        : '';
    const candidateBody =
      headerLines.join('\n') +
      [...selectedLines, entryLines.join('\n')].join('\n\n') +
      moreNotice +
      footer;

    const testHref = `mailto:?subject=${encodeURIComponent(truncateText(subject, 140))}&body=${encodeURIComponent(candidateBody.replace(/\r?\n/g, '\r\n'))}`;
    if (testHref.length > MAX_MAILTO_LENGTH && included > 0) {
      break;
    }
    selectedLines.push(entryLines.join('\n'));
    included += 1;
  }

  const remaining = items.length - included;
  const tailLines = [];
  if (remaining > 0) {
    tailLines.push(`… et ${remaining} autre(s) événement(s) sur GeoWatch.`);
  }
  if (safePageUrl) {
    tailLines.push(`Consulter la veille : ${safePageUrl}`);
  }

  const body =
    headerLines.join('\n') +
    (selectedLines.length > 0 ? selectedLines.join('\n\n') : 'Aucun événement à partager.') +
    (tailLines.length > 0 ? `\n\n${tailLines.join('\n')}` : '');

  return buildMailtoHref(subject, body);
}
