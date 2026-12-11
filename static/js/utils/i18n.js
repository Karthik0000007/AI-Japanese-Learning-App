/**
 * static/js/utils/i18n.js — The interface in English or Japanese, without a library.
 *
 * The text lives in static/i18n/en.json and ja.json, under the same keys
 * (tests/test_i18n.py checks that they match and that every key used exists).
 * The ui_language setting is one of:
 *   "en"     English
 *   "ja"     日本語
 *   "ja+en"  日本語, with the English text as a tooltip on labels (v-t)
 *
 * In templates:  {{ t('dash.title') }}, {{ t('dash.mastered', { n: 3, total: 10 }) }}
 *                <button v-t="'common.save'"></button>   (text + English tooltip in ja+en)
 */
const i18n = Vue.reactive({ lang: "en", messages: { en: {}, ja: {} } });
const UI_LANGUAGES = ["en", "ja", "ja+en"];

function _fill(text, params) {
  for (const [k, v] of Object.entries(params || {})) text = text.split(`{${k}}`).join(String(v));
  return text;
}

/** The text for `key` in the current language (English if the key has no translation). */
function t(key, params) {
  const table = i18n.lang === "en" ? i18n.messages.en : i18n.messages.ja;
  return _fill(table[key] ?? i18n.messages.en[key] ?? key, params);
}

/** The English text, as a hint next to the Japanese ("ja+en" only); "" otherwise. */
function tHint(key, params) {
  return i18n.lang === "ja+en" ? _fill(i18n.messages.en[key] ?? "", params) : "";
}

function setUiLanguage(lang) {
  i18n.lang = UI_LANGUAGES.includes(lang) ? lang : "en";
  document.documentElement.lang = i18n.lang === "en" ? "en" : "ja";
}

/** Load both dictionaries and the saved language. English if anything fails. */
async function loadI18n() {
  const json = (url) => fetch(url).then((r) => (r.ok ? r.json() : {})).catch(() => ({}));
  const [en, ja, settings] = await Promise.all([
    json("/static/i18n/en.json"), json("/static/i18n/ja.json"), json("/api/settings"),
  ]);
  i18n.messages = { en, ja };
  setUiLanguage(settings.ui_language);
}

/** v-t="'key'": the element's text, plus the English as its tooltip in "ja+en" mode. */
function _applyT(el) {
  el.textContent = t(el._tKey);
  const hint = tHint(el._tKey);
  if (hint) el.title = hint;
  else el.removeAttribute("title");
}
const vT = {
  mounted(el, binding) {
    el._tKey = binding.value;
    // A watchEffect, so the text follows a change of language without a re-render
    el._tStop = Vue.watchEffect(() => _applyT(el));
  },
  updated(el, binding) {
    if (el._tKey !== binding.value) {
      el._tKey = binding.value;
      _applyT(el);
    }
  },
  unmounted(el) {
    el._tStop?.();
  },
};
