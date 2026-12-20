// @vitest-environment jsdom
/* global process */
import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  STORAGE_KEY,
  SUPPORTED_LANGUAGES,
  applyTranslations,
  captureBaseline,
  detectInitialLanguage,
  normalizeLanguage,
  restoreBaseline,
  splitLeadSentence,
} from './landingI18n';

const publicLocalesDir = path.resolve(process.cwd(), 'public/locales');
const rootLocalesDir = path.resolve(process.cwd(), '../locales');
const indexHtmlPath = path.resolve(process.cwd(), 'index.html');

function loadJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, 'utf8'));
}

describe('landing i18n', () => {
  it('keeps public locales in sync with root locales and complete for index.html', () => {
    const html = fs.readFileSync(indexHtmlPath, 'utf8');
    document.documentElement.innerHTML = html;

    const textKeys = Array.from(document.querySelectorAll('[data-i18n]')).map((el) => el.getAttribute('data-i18n'));
    const splitKeys = Array.from(document.querySelectorAll('[data-i18n-split]')).map((el) => el.getAttribute('data-i18n-split'));
    const leadKeys = Array.from(document.querySelectorAll('[data-i18n-lead]')).map((el) => el.getAttribute('data-i18n-lead'));
    const listKeys = Array.from(document.querySelectorAll('[data-i18n-list]')).map((el) => el.getAttribute('data-i18n-list'));

    expect(textKeys.length).toBeGreaterThan(30);
    expect(splitKeys.length).toBe(6);
    expect(leadKeys.length).toBe(7);
    expect(listKeys).toEqual(['included_bullets']);

    for (const { code } of SUPPORTED_LANGUAGES) {
      const publicData = loadJson(path.join(publicLocalesDir, `${code}.json`));
      const rootPath = path.join(rootLocalesDir, `${code}.json`);
      if (fs.existsSync(rootPath)) {
        expect(publicData).toEqual(loadJson(rootPath));
      }

      for (const key of [...textKeys, ...splitKeys, ...leadKeys]) {
        expect(typeof publicData[key], `${code}:${key}`).toBe('string');
        expect(publicData[key].trim().length, `${code}:${key}`).toBeGreaterThan(0);
      }
      for (const key of listKeys) {
        expect(Array.isArray(publicData[key]), `${code}:${key}`).toBe(true);
        expect(publicData[key].length, `${code}:${key}`).toBe(4);
      }
    }
  });

  it('applies all 7 translations to index.html and restores English baseline', () => {
    const html = fs.readFileSync(indexHtmlPath, 'utf8');
    document.documentElement.innerHTML = html;
    const baseline = captureBaseline(document);
    const originalH1 = document.querySelector('h1').textContent;
    const originalHtml = document.body.innerHTML;

    for (const { code } of SUPPORTED_LANGUAGES) {
      const locale = loadJson(path.join(publicLocalesDir, `${code}.json`));
      applyTranslations(document, locale, baseline);

      expect(document.querySelector('h1').textContent).toBe(locale.hero_tagline);
      expect(document.querySelector('[data-i18n="how_works"]').textContent).toBe(locale.how_works);

      const splitItems = document.querySelectorAll('[data-i18n-split]');
      for (const item of splitItems) {
        expect(item.querySelector('h3').textContent.length).toBeGreaterThan(0);
        expect(item.querySelector('p').textContent.length).toBeGreaterThan(0);
      }

      const leadItems = document.querySelectorAll('[data-i18n-lead]');
      for (const item of leadItems) {
        expect(item.querySelector('b')?.textContent.length).toBeGreaterThan(0);
        expect(item.textContent.length).toBeGreaterThan(item.querySelector('b').textContent.length);
      }

      const bullets = document.querySelectorAll('[data-i18n-list="included_bullets"] > li');
      expect(bullets).toHaveLength(4);
      bullets.forEach((li) => {
        expect(li.querySelector('b')?.textContent.length).toBeGreaterThan(0);
      });
    }

    restoreBaseline(baseline);
    expect(document.querySelector('h1').textContent).toBe(originalH1);
    expect(document.body.innerHTML).toBe(originalHtml);
  });

  it('normalizes and detects initial language in priority order', () => {
    expect(normalizeLanguage('id-ID')).toBe('id');
    expect(normalizeLanguage('zh_CN')).toBe('zh');
    expect(normalizeLanguage('fr-FR')).toBeNull();

    const storage = new Map([[STORAGE_KEY, 'ja']]);
    const mockStorage = { getItem: (k) => storage.get(k) ?? null };

    expect(detectInitialLanguage({
      search: '?lang=es',
      storage: mockStorage,
      navigatorLanguages: ['ru-RU'],
    })).toBe('es');

    expect(detectInitialLanguage({
      search: '?lang=unknown',
      storage: mockStorage,
      navigatorLanguages: ['ru-RU'],
    })).toBe('ja');

    expect(detectInitialLanguage({
      search: '',
      storage: { getItem: () => null },
      navigatorLanguages: ['fr', 'hi-IN'],
    })).toBe('hi');

    expect(detectInitialLanguage({
      search: '',
      storage: null,
      navigatorLanguages: ['fr'],
    })).toBe('en');
  });

  it('splits Latin and CJK compound sentences cleanly', () => {
    expect(splitLeadSentence('Mock interviews & reports. Questions tailored to your resume.', { stripTrailingDot: true }))
      .toEqual(['Mock interviews & reports', 'Questions tailored to your resume.']);

    expect(splitLeadSentence('模擬面接＆レポート。履歴書と職務要件に合わせた質問。', { stripTrailingDot: true }))
      .toEqual(['模擬面接＆レポート', '履歴書と職務要件に合わせた質問。']);

    expect(splitLeadSentence('Have a role in mind? Bring its job description.'))
      .toEqual(['Have a role in mind?', 'Bring its job description.']);
  });
});
