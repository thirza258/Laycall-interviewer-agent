export const STORAGE_KEY = 'laycall_lang';

export const SUPPORTED_LANGUAGES = [
  { code: 'en', label: 'English' },
  { code: 'id', label: 'Bahasa Indonesia' },
  { code: 'es', label: 'Español' },
  { code: 'ja', label: '日本語' },
  { code: 'zh', label: '中文' },
  { code: 'ru', label: 'Русский' },
  { code: 'hi', label: 'हिन्दी' },
];

const SUPPORTED_CODES = new Set(SUPPORTED_LANGUAGES.map((item) => item.code));

/**
 * Normalize a BCP-47 language tag (e.g. "id-ID", "zh_CN") to a supported code.
 */
export function normalizeLanguage(raw) {
  if (typeof raw !== 'string') return null;
  const cleaned = raw.trim().toLowerCase().replace(/_/g, '-');
  if (!cleaned) return null;
  if (SUPPORTED_CODES.has(cleaned)) return cleaned;
  const base = cleaned.split('-')[0];
  return SUPPORTED_CODES.has(base) ? base : null;
}

/**
 * Determine the initial language from ?lang= query param, saved preference,
 * or browser navigator languages, falling back to English.
 */
export function detectInitialLanguage({ search = '', storage = null, navigatorLanguages = [] } = {}) {
  try {
    const params = new URLSearchParams(search);
    const fromQuery = normalizeLanguage(params.get('lang'));
    if (fromQuery) return fromQuery;
  } catch {
    // Ignore malformed query strings.
  }

  try {
    const fromStorage = normalizeLanguage(storage?.getItem(STORAGE_KEY));
    if (fromStorage) return fromStorage;
  } catch {
    // Ignore unavailable storage (e.g., restricted browser contexts).
  }

  for (const candidate of navigatorLanguages || []) {
    const matched = normalizeLanguage(candidate);
    if (matched) return matched;
  }

  return 'en';
}

/**
 * Split a compound sentence like "Title. Description..." into [lead, rest].
 */
export function splitLeadSentence(text, { stripTrailingDot = false } = {}) {
  const source = String(text ?? '').trim();
  if (!source) return ['', ''];
  const match = source.match(/^([^.。।?？]+(?:[.?]\s+|。|।|？))([\s\S]*)$/);
  if (!match) return [source, ''];
  let lead = match[1].trim();
  if (stripTrailingDot) {
    lead = lead.replace(/[.。।]+$/, '');
  }
  return [lead, match[2].trim()];
}

function setBoldLead(element, text) {
  const [lead, rest] = splitLeadSentence(text);
  const bold = element.ownerDocument.createElement('b');
  bold.textContent = lead;
  if (rest) {
    element.replaceChildren(bold, ` ${rest}`);
  } else {
    element.replaceChildren(bold);
  }
}

/**
 * Snapshot the initial server/static English DOM nodes for lossless restoration.
 */
export function captureBaseline(root) {
  const snapshot = [];
  const elements = root.querySelectorAll('[data-i18n], [data-i18n-split], [data-i18n-lead], [data-i18n-list]');
  for (const element of elements) {
    snapshot.push({
      element,
      nodes: Array.from(element.childNodes, (node) => node.cloneNode(true)),
    });
  }
  return snapshot;
}

/**
 * Restore the original English DOM snapshot captured at startup.
 */
export function restoreBaseline(baseline) {
  for (const { element, nodes } of baseline) {
    element.replaceChildren(...nodes.map((node) => node.cloneNode(true)));
  }
}

/**
 * Apply a loaded translation map to the annotated landing page DOM.
 */
export function applyTranslations(root, translations, baseline) {
  if (!translations) {
    if (baseline) restoreBaseline(baseline);
    return;
  }

  for (const element of root.querySelectorAll('[data-i18n]')) {
    const key = element.getAttribute('data-i18n');
    if (typeof translations[key] === 'string') {
      element.textContent = translations[key];
    }
  }

  for (const element of root.querySelectorAll('[data-i18n-split]')) {
    const key = element.getAttribute('data-i18n-split');
    if (typeof translations[key] !== 'string') continue;
    const [heading, body] = splitLeadSentence(translations[key], { stripTrailingDot: true });
    const h3 = element.querySelector('h3');
    const p = element.querySelector('p');
    if (h3 && heading) h3.textContent = heading;
    if (p && body) p.textContent = body;
  }

  for (const element of root.querySelectorAll('[data-i18n-lead]')) {
    const key = element.getAttribute('data-i18n-lead');
    if (typeof translations[key] === 'string') {
      setBoldLead(element, translations[key]);
    }
  }

  for (const element of root.querySelectorAll('[data-i18n-list]')) {
    const key = element.getAttribute('data-i18n-list');
    const items = translations[key];
    if (!Array.isArray(items)) continue;
    const children = Array.from(element.children);
    items.forEach((value, index) => {
      if (children[index] && typeof value === 'string') {
        setBoldLead(children[index], value);
      }
    });
  }
}
