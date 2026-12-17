/**
 * Gestion du thème clair / sombre :
 * - Persiste le choix utilisateur dans localStorage (`geowatch-theme`)
 * - Suit la préférence système (`prefers-color-scheme`) par défaut
 * - Met à jour le bouton de bascule (icône, libellé et attributs ARIA)
 */

const STORAGE_KEY = 'geowatch-theme';

const SUN_ICON = `
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
       stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <circle cx="12" cy="12" r="4"></circle>
    <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"></path>
  </svg>
`;

const MOON_ICON = `
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
       stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>
  </svg>
`;

function getStoredTheme() {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    if (value === 'light' || value === 'dark') {
      return value;
    }
  } catch {
    // Ignore storage access errors (navigation privée / restrictions navigateur).
  }
  return null;
}

function saveTheme(theme) {
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // Ignore storage access errors.
  }
}

function getSystemTheme() {
  if (typeof window !== 'undefined' && window.matchMedia) {
    return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  }
  return 'dark';
}

function resolveInitialTheme() {
  const fromDom = document.documentElement.dataset.theme;
  if (fromDom === 'light' || fromDom === 'dark') {
    return fromDom;
  }
  return getStoredTheme() || getSystemTheme();
}

function updateToggleButton(button, theme) {
  if (!button) return;
  const isDark = theme === 'dark';
  const nextLabel = isDark ? 'Mode clair' : 'Mode sombre';
  const ariaLabel = isDark ? 'Activer le mode clair' : 'Activer le mode sombre';

  button.innerHTML = `${isDark ? SUN_ICON : MOON_ICON}<span>${nextLabel}</span>`;
  button.setAttribute('aria-label', ariaLabel);
  button.setAttribute('title', ariaLabel);
  button.setAttribute('aria-pressed', String(!isDark));
}

export function applyTheme(theme, button) {
  const normalized = theme === 'light' ? 'light' : 'dark';
  document.documentElement.dataset.theme = normalized;
  updateToggleButton(button, normalized);
}

export function initTheme(button) {
  let currentTheme = resolveInitialTheme();
  applyTheme(currentTheme, button);

  if (button) {
    button.addEventListener('click', () => {
      currentTheme = currentTheme === 'dark' ? 'light' : 'dark';
      saveTheme(currentTheme);
      applyTheme(currentTheme, button);
    });
  }

  if (typeof window !== 'undefined' && window.matchMedia) {
    const mediaQuery = window.matchMedia('(prefers-color-scheme: light)');
    const onSystemChange = (event) => {
      if (getStoredTheme() !== null) return;
      currentTheme = event.matches ? 'light' : 'dark';
      applyTheme(currentTheme, button);
    };
    if (typeof mediaQuery.addEventListener === 'function') {
      mediaQuery.addEventListener('change', onSystemChange);
    } else if (typeof mediaQuery.addListener === 'function') {
      mediaQuery.addListener(onSystemChange);
    }
  }
}
