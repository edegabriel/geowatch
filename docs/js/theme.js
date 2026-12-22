/**
 * Gestion du thème (Système / Clair / Sombre) via un menu dépliant :
 * - Persiste le mode choisi dans localStorage (`geowatch-theme`: 'system' | 'light' | 'dark')
 * - Suit dynamiquement la préférence système (`prefers-color-scheme`) en mode 'system'
 * - Gère l'ouverture/fermeture du menu (clic extérieur, Échap, navigation clavier)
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

const SYSTEM_ICON = `
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
       stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <rect x="2" y="3" width="20" height="14" rx="2"></rect>
    <path d="M8 21h8M12 17v4"></path>
  </svg>
`;

const CHEVRON_ICON = `
  <svg class="theme-chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
       stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="m6 9 6 6 6-6"></path>
  </svg>
`;

const CHECK_ICON = `
  <svg class="theme-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"
       stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M20 6 9 17l-5-5"></path>
  </svg>
`;

const MODE_META = {
  system: { label: 'Système', icon: SYSTEM_ICON },
  light: { label: 'Clair', icon: SUN_ICON },
  dark: { label: 'Sombre', icon: MOON_ICON },
};

export function normalizeThemeMode(value) {
  return value === 'light' || value === 'dark' || value === 'system' ? value : 'system';
}

function getStoredMode() {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    if (value === 'light' || value === 'dark' || value === 'system') {
      return value;
    }
  } catch {
    // Ignore storage access errors (navigation privée / restrictions navigateur).
  }
  return null;
}

function saveMode(mode) {
  try {
    localStorage.setItem(STORAGE_KEY, mode);
  } catch {
    // Ignore storage access errors.
  }
}

export function getSystemTheme() {
  if (typeof window !== 'undefined' && window.matchMedia) {
    return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  }
  return 'dark';
}

export function resolveEffectiveTheme(mode) {
  const normalized = normalizeThemeMode(mode);
  if (normalized === 'light' || normalized === 'dark') {
    return normalized;
  }
  return getSystemTheme();
}

function resolveInitialMode() {
  const stored = getStoredMode();
  if (stored) return stored;
  if (typeof document !== 'undefined') {
    const fromDom = document.documentElement.dataset.themeMode;
    if (fromDom === 'light' || fromDom === 'dark' || fromDom === 'system') {
      return fromDom;
    }
  }
  return 'system';
}

function renderMenuOptions(menu) {
  if (!menu) return;
  menu.querySelectorAll('.theme-option').forEach((option) => {
    const mode = normalizeThemeMode(option.dataset.themeValue);
    const meta = MODE_META[mode];
    option.innerHTML = `${meta.icon}<span>${meta.label}</span>${CHECK_ICON}`;
  });
}

function updateThemeUi(button, menu, mode, effectiveTheme) {
  const meta = MODE_META[mode] || MODE_META.system;

  if (button) {
    const modeDesc =
      mode === 'system'
        ? `Thème : Système (${effectiveTheme === 'light' ? 'clair' : 'sombre'})`
        : `Thème : ${meta.label}`;
    button.innerHTML = `${meta.icon}<span>${meta.label}</span>${CHEVRON_ICON}`;
    button.setAttribute('aria-label', `${modeDesc} — ouvrir le menu de thème`);
    button.setAttribute('title', modeDesc);
  }

  if (menu) {
    menu.querySelectorAll('.theme-option').forEach((option) => {
      const isActive = option.dataset.themeValue === mode;
      option.classList.toggle('active', isActive);
      option.setAttribute('aria-checked', String(isActive));
    });
  }
}

export function applyTheme(mode, button, menu) {
  const normalizedMode = normalizeThemeMode(mode);
  const effectiveTheme = resolveEffectiveTheme(normalizedMode);
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.themeMode = normalizedMode;
    document.documentElement.dataset.theme = effectiveTheme;
  }
  updateThemeUi(button, menu, normalizedMode, effectiveTheme);
  return { mode: normalizedMode, theme: effectiveTheme };
}

export function initTheme(button, menuArg, containerArg) {
  const menu =
    menuArg ||
    (typeof document !== 'undefined' ? document.getElementById('themeMenu') : null);
  const container =
    containerArg ||
    (button && button.closest ? button.closest('.theme-dropdown') : null) ||
    (typeof document !== 'undefined' ? document.getElementById('themeDropdown') : null);

  let currentMode = resolveInitialMode();
  renderMenuOptions(menu);
  applyTheme(currentMode, button, menu);

  const isMenuOpen = () => Boolean(menu && !menu.hidden);

  const setMenuOpen = (open, focusSelected = false) => {
    if (!menu || !button) return;
    menu.hidden = !open;
    button.setAttribute('aria-expanded', String(open));
    if (open && focusSelected) {
      const target =
        menu.querySelector('.theme-option.active') ||
        menu.querySelector('.theme-option');
      if (target) target.focus();
    }
  };

  const selectMode = (nextMode) => {
    currentMode = normalizeThemeMode(nextMode);
    saveMode(currentMode);
    applyTheme(currentMode, button, menu);
    setMenuOpen(false);
  };

  if (button && menu) {
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      setMenuOpen(!isMenuOpen());
    });

    button.addEventListener('keydown', (event) => {
      if (event.key === 'ArrowDown' || event.key === 'Enter' || event.key === ' ') {
        if (!isMenuOpen()) {
          event.preventDefault();
          setMenuOpen(true, true);
        }
      } else if (event.key === 'Escape' && isMenuOpen()) {
        event.preventDefault();
        setMenuOpen(false);
      }
    });

    menu.addEventListener('click', (event) => {
      const option = event.target.closest('.theme-option');
      if (!option) return;
      selectMode(option.dataset.themeValue);
      button.focus();
    });

    menu.addEventListener('keydown', (event) => {
      const options = Array.from(menu.querySelectorAll('.theme-option'));
      if (!options.length) return;
      const idx = options.indexOf(document.activeElement);

      if (event.key === 'Escape') {
        event.preventDefault();
        setMenuOpen(false);
        button.focus();
      } else if (event.key === 'ArrowDown') {
        event.preventDefault();
        options[(idx + 1 + options.length) % options.length].focus();
      } else if (event.key === 'ArrowUp') {
        event.preventDefault();
        options[(idx - 1 + options.length) % options.length].focus();
      } else if (event.key === 'Home') {
        event.preventDefault();
        options[0].focus();
      } else if (event.key === 'End') {
        event.preventDefault();
        options[options.length - 1].focus();
      } else if (event.key === 'Tab') {
        setMenuOpen(false);
      }
    });

    document.addEventListener('click', (event) => {
      if (!isMenuOpen()) return;
      if (container && container.contains(event.target)) return;
      setMenuOpen(false);
    });
  }

  if (typeof window !== 'undefined' && window.matchMedia) {
    const mediaQuery = window.matchMedia('(prefers-color-scheme: light)');
    const onSystemChange = () => {
      if (currentMode !== 'system') return;
      applyTheme(currentMode, button, menu);
    };
    if (typeof mediaQuery.addEventListener === 'function') {
      mediaQuery.addEventListener('change', onSystemChange);
    } else if (typeof mediaQuery.addListener === 'function') {
      mediaQuery.addListener(onSystemChange);
    }
  }
}
