/**
 * Génération sécurisée de liens `mailto:` pour partager un événement.
 * - N'inclut que des URLs validées (`http:` / `https:`)
 * - Respecte la limite pratique de longueur des URIs `mailto:` (~1800 caractères)
 */

import { sanitizeUrl } from './sanitize.js';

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
  const title = cluster?.title || 'Actualité internationale';
  const critTag = cluster?.is_critical ? ' [ALERTE]' : '';
  const subject = `[GeoWatch]${critTag} ${title}`;

  const countries = (cluster?.countries || []).slice(0, 4).join(', ') || 'International';
  const topics = (cluster?.topics || []).slice(0, 2).join(', ');
  const safeMainUrl = sanitizeUrl(cluster?.url);
  const otherUrls = (cluster?.sources || [])
    .slice(1, 4)
    .map((s) => {
      const url = sanitizeUrl(s?.url);
      return url ? `- ${s.name || 'Source'} : ${url}` : '';
    })
    .filter(Boolean);

  const lines = [title, ''];
  lines.push(`Zone : ${countries}${topics ? ` | Thème : ${topics}` : ''}`);
  if (cluster?.source_name) {
    const pub = cluster.published_label ? ` (${cluster.published_label})` : '';
    lines.push(`Source : ${cluster.source_name}${pub}`);
  }
  if (cluster?.summary) {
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
