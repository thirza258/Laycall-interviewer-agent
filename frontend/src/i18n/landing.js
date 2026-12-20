import {
  STORAGE_KEY,
  applyTranslations,
  captureBaseline,
  detectInitialLanguage,
  normalizeLanguage,
  restoreBaseline,
} from './landingI18n.js';

const localeCache = new Map();

async function fetchLocale(lang) {
  if (localeCache.has(lang)) return localeCache.get(lang);
  const response = await fetch(`/locales/${encodeURIComponent(lang)}.json`);
  if (!response.ok) {
    throw new Error(`Failed to load locale ${lang}: ${response.status}`);
  }
  const data = await response.json();
  localeCache.set(lang, data);
  return data;
}

function updateQueryParam(lang) {
  try {
    const url = new URL(window.location.href);
    if (lang === 'en') {
      url.searchParams.delete('lang');
    } else {
      url.searchParams.set('lang', lang);
    }
    window.history.replaceState({}, '', `${url.pathname}${url.search}${url.hash}`);
  } catch {
    // Ignore history restrictions.
  }
}

function savePreference(lang) {
  try {
    window.localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    // Ignore unavailable localStorage.
  }
}

function initLandingI18n() {
  const select = document.getElementById('lang-switcher');
  const baseline = captureBaseline(document);
  let activeRequest = 0;

  async function setLanguage(rawLang, { persist = true, updateUrl = true } = {}) {
    const lang = normalizeLanguage(rawLang) || 'en';
    const requestId = ++activeRequest;

    if (select && select.value !== lang) {
      select.value = lang;
    }

    if (lang === 'en') {
      restoreBaseline(baseline);
      document.documentElement.lang = 'en';
      if (persist) savePreference('en');
      if (updateUrl) updateQueryParam('en');
      return;
    }

    try {
      const translations = await fetchLocale(lang);
      if (requestId !== activeRequest) return;
      applyTranslations(document, translations, baseline);
      document.documentElement.lang = lang;
      if (persist) savePreference(lang);
      if (updateUrl) updateQueryParam(lang);
    } catch {
      if (requestId !== activeRequest) return;
      restoreBaseline(baseline);
      document.documentElement.lang = 'en';
      if (select) select.value = 'en';
    }
  }

  if (select) {
    select.addEventListener('change', (event) => {
      setLanguage(event.target.value, { persist: true, updateUrl: true });
    });
  }

  const initialLang = detectInitialLanguage({
    search: window.location.search,
    storage: window.localStorage,
    navigatorLanguages: navigator.languages || (navigator.language ? [navigator.language] : []),
  });

  if (select) select.value = initialLang;
  if (initialLang !== 'en') {
    setLanguage(initialLang, { persist: false, updateUrl: false });
  }
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initLandingI18n);
} else {
  initLandingI18n();
}
