/**
 * Drapeaux SVG vectoriels représentant la langue d'origine des résumés.
 * L'utilisation de SVG garantit un rendu fidèle sur tous les OS (Linux, Windows, macOS).
 */

const FLAG_SVGS = {
  fr: '<rect width="6" height="12" fill="#0055A4"/><rect x="6" width="6" height="12" fill="#FFFFFF"/><rect x="12" width="6" height="12" fill="#EF4135"/>',
  en: '<rect width="18" height="12" fill="#012169"/><path d="M0 0L18 12M18 0L0 12" stroke="#FFFFFF" stroke-width="2.4"/><path d="M0 0L18 12M18 0L0 12" stroke="#C8102E" stroke-width="1.2"/><path d="M9 0V12M0 6H18" stroke="#FFFFFF" stroke-width="4"/><path d="M9 0V12M0 6H18" stroke="#C8102E" stroke-width="2.2"/>',
  es: '<rect width="18" height="12" fill="#AA151B"/><rect y="3" width="18" height="6" fill="#F1BF00"/>',
  de: '<rect width="18" height="4" fill="#000000"/><rect y="4" width="18" height="4" fill="#DD0000"/><rect y="8" width="18" height="4" fill="#FFCE00"/>',
  it: '<rect width="6" height="12" fill="#009246"/><rect x="6" width="6" height="12" fill="#FFFFFF"/><rect x="12" width="6" height="12" fill="#CE2B37"/>',
  pt: '<rect width="7" height="12" fill="#006600"/><rect x="7" width="11" height="12" fill="#FF0000"/><circle cx="7" cy="6" r="2.2" fill="#FFCC00"/>',
  ru: '<rect width="18" height="4" fill="#FFFFFF"/><rect y="4" width="18" height="4" fill="#0039A6"/><rect y="8" width="18" height="4" fill="#D52B1E"/>',
  ar: '<rect width="18" height="12" fill="#006C35"/><rect x="3.5" y="4.2" width="11" height="1.5" rx="0.7" fill="#FFFFFF"/><rect x="4.5" y="7.2" width="9" height="0.9" rx="0.4" fill="#FFFFFF"/>',
  zh: '<rect width="18" height="12" fill="#DE2910"/><polygon points="4.5,2 5.1,3.9 7,3.9 5.5,5 6.1,6.8 4.5,5.7 2.9,6.8 3.5,5 2,3.9 3.9,3.9" fill="#FFDE00"/>',
  ja: '<rect width="18" height="12" fill="#FFFFFF"/><circle cx="9" cy="6" r="3.4" fill="#BC002D"/>',
  ko: '<rect width="18" height="12" fill="#FFFFFF"/><path d="M9 2.8A3.2 3.2 0 0 1 9 9.2A1.6 1.6 0 0 1 9 6A1.6 1.6 0 0 0 9 2.8Z" fill="#CD2E3A"/><path d="M9 9.2A3.2 3.2 0 0 1 9 2.8A1.6 1.6 0 0 0 9 6A1.6 1.6 0 0 1 9 9.2Z" fill="#0047A0"/>',
  nl: '<rect width="18" height="4" fill="#AE1C28"/><rect y="4" width="18" height="4" fill="#FFFFFF"/><rect y="8" width="18" height="4" fill="#21468B"/>',
  pl: '<rect width="18" height="6" fill="#FFFFFF"/><rect y="6" width="18" height="6" fill="#DC143C"/>',
  uk: '<rect width="18" height="6" fill="#0057B7"/><rect y="6" width="18" height="6" fill="#FFD700"/>',
  tr: '<rect width="18" height="12" fill="#E30A17"/><circle cx="7.4" cy="6" r="3" fill="#FFFFFF"/><circle cx="8.3" cy="6" r="2.4" fill="#E30A17"/><circle cx="11.2" cy="6" r="1" fill="#FFFFFF"/>',
  he: '<rect width="18" height="12" fill="#FFFFFF"/><rect y="1.5" width="18" height="1.6" fill="#0038B8"/><rect y="8.9" width="18" height="1.6" fill="#0038B8"/><polygon points="9,3.9 10.9,7.3 7.1,7.3" fill="none" stroke="#0038B8" stroke-width="0.7"/><polygon points="9,8.1 10.9,4.7 7.1,4.7" fill="none" stroke="#0038B8" stroke-width="0.7"/>',
  hi: '<rect width="18" height="4" fill="#FF9933"/><rect y="4" width="18" height="4" fill="#FFFFFF"/><rect y="8" width="18" height="4" fill="#138808"/><circle cx="9" cy="6" r="1.4" fill="none" stroke="#000080" stroke-width="0.6"/>',
  fa: '<rect width="18" height="4" fill="#239F40"/><rect y="4" width="18" height="4" fill="#FFFFFF"/><rect y="8" width="18" height="4" fill="#DA0000"/><circle cx="9" cy="6" r="1.2" fill="#DA0000"/>',
  sv: '<rect width="18" height="12" fill="#006AA7"/><rect x="5" width="2.4" height="12" fill="#FECC00"/><rect y="4.8" width="18" height="2.4" fill="#FECC00"/>',
  no: '<rect width="18" height="12" fill="#BA0C2F"/><rect x="4.5" width="3.4" height="12" fill="#FFFFFF"/><rect y="4.3" width="18" height="3.4" fill="#FFFFFF"/><rect x="5.4" width="1.6" height="12" fill="#00205B"/><rect y="5.2" width="18" height="1.6" fill="#00205B"/>',
  da: '<rect width="18" height="12" fill="#C8102E"/><rect x="5" width="2.2" height="12" fill="#FFFFFF"/><rect y="4.9" width="18" height="2.2" fill="#FFFFFF"/>',
  fi: '<rect width="18" height="12" fill="#FFFFFF"/><rect x="5" width="2.8" height="12" fill="#003580"/><rect y="4.6" width="18" height="2.8" fill="#003580"/>',
  el: '<rect width="18" height="12" fill="#0D5EAF"/><rect y="1.5" width="18" height="1.3" fill="#FFFFFF"/><rect y="4.2" width="18" height="1.3" fill="#FFFFFF"/><rect y="6.9" width="18" height="1.3" fill="#FFFFFF"/><rect y="9.6" width="18" height="1.3" fill="#FFFFFF"/><rect width="7" height="6.8" fill="#0D5EAF"/><rect x="2.8" width="1.4" height="6.8" fill="#FFFFFF"/><rect y="2.7" width="7" height="1.4" fill="#FFFFFF"/>',
  ro: '<rect width="6" height="12" fill="#002B7F"/><rect x="6" width="6" height="12" fill="#FCD116"/><rect x="12" width="6" height="12" fill="#CE1126"/>',
  cs: '<rect width="18" height="6" fill="#FFFFFF"/><rect y="6" width="18" height="6" fill="#D7141A"/><polygon points="0,0 8.5,6 0,12" fill="#11457E"/>',
  hu: '<rect width="18" height="4" fill="#CE2939"/><rect y="4" width="18" height="4" fill="#FFFFFF"/><rect y="8" width="18" height="4" fill="#477050"/>',
  id: '<rect width="18" height="6" fill="#CE1126"/><rect y="6" width="18" height="6" fill="#FFFFFF"/>',
  vi: '<rect width="18" height="12" fill="#DA251D"/><polygon points="9,2.5 9.9,5.1 12.6,5.1 10.4,6.7 11.2,9.3 9,7.7 6.8,9.3 7.6,6.7 5.4,5.1 8.1,5.1" fill="#FFFF00"/>',
  th: '<rect width="18" height="2" fill="#A51931"/><rect y="2" width="18" height="2" fill="#F4F5F8"/><rect y="4" width="18" height="4" fill="#2D2A4A"/><rect y="8" width="18" height="2" fill="#F4F5F8"/><rect y="10" width="18" height="2" fill="#A51931"/>',
};

export function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function sanitizeUrl(value) {
  if (typeof value !== 'string') return '';
  const trimmed = value.trim();
  if (!trimmed) return '';
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
      return parsed.href;
    }
  } catch {
    return '';
  }
  return '';
}

export function renderLangFlag(langCode, langLabel, langFlagEmoji) {
  const code = (langCode || 'unknown').toLowerCase();
  const label = langLabel || "Langue d'origine inconnue";
  const tooltip =
    code !== 'fr' && code !== 'unknown'
      ? `Langue d'origine : ${label} (traduit en français)`
      : `Langue d'origine : ${label}`;

  const svgInner = FLAG_SVGS[code];
  const graphic = svgInner
    ? `<svg class="lang-flag-svg" viewBox="0 0 18 12" width="20" height="14" aria-hidden="true">${svgInner}</svg>`
    : `<span class="lang-flag-emoji" aria-hidden="true">${escapeHtml(langFlagEmoji || '🌐')}</span>`;

  return `<span class="lang-flag" data-lang="${escapeHtml(code)}" title="${escapeHtml(tooltip)}" aria-label="${escapeHtml(tooltip)}">${graphic}</span>`;
}
