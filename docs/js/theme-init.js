(function () {
  try {
    var saved = localStorage.getItem('geowatch-theme');
    var mode = saved === 'light' || saved === 'dark' || saved === 'system' ? saved : 'system';
    var theme = mode === 'light' || mode === 'dark'
      ? mode
      : (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');
    document.documentElement.dataset.themeMode = mode;
    document.documentElement.dataset.theme = theme;
  } catch (e) {
    document.documentElement.dataset.themeMode = 'system';
    document.documentElement.dataset.theme = 'dark';
  }
})();
