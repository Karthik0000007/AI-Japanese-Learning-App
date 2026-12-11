/**
 * static/js/views/Settings.js — Study settings, saved to the server (/api/settings).
 *
 * Each change is saved at once. The server validates every value
 * (core/settings_store.py), so a bad value is reported, not stored.
 */
const DECKS = ["N5", "N4", "N3", "N2", "N1", "business", "mine"];
const deckName = (id) => (id.startsWith("N") ? id : t("deck." + id));

const SettingsView = {
  name: "Settings",
  setup() {
    const { ref, onMounted } = Vue;

    const values = ref(null);
    const saved = ref("");       // key of the setting saved last, for the ✓
    const error = ref("");
    const preview = ref(null);   // how many new cards the current decks offer today

    async function load() {
      const res = await fetch("/api/settings");
      values.value = await res.json();
      loadPreview();
    }

    async function loadPreview() {
      const res = await fetch("/api/cards/new?limit=100");
      preview.value = res.ok ? (await res.json()).length : null;
    }

    async function save(key, value) {
      error.value = "";
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key, value }),
      });
      if (!res.ok) {
        error.value = (await res.json()).detail ?? t("common.not_saved");
        await load();               // show what is really stored
        return;
      }
      values.value[key] = value;
      if (key === "ui_language") setUiLanguage(value);   // the whole interface switches at once
      saved.value = key;
      setTimeout(() => { if (saved.value === key) saved.value = ""; }, 1500);
      if (["study_decks", "study_types", "new_cards_per_day"].includes(key)) loadPreview();
    }

    function toggle(key, item) {
      const list = values.value[key];
      const next = list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
      if (next.length === 0) {
        error.value = t("settings.choose_one");
        return;
      }
      save(key, next);
    }

    function saveNumber(key, event) {
      const n = parseInt(event.target.value, 10);
      if (!Number.isNaN(n)) save(key, n);
    }

    onMounted(load);
    return { DECKS, deckName, values, saved, error, preview, save, toggle, saveNumber };
  },

  template: `
  <div style="max-width:640px">
    <h1 class="section-title">{{ t('settings.title') }}</h1>
    <div v-if="!values" class="muted">{{ t('common.loading') }}</div>

    <template v-else>
      <p v-if="error" class="card mt-1" style="color:var(--err)">{{ error }}</p>

      <section class="card mt-2">
        <h2 class="settings-title">{{ t('settings.ui') }} <span lang="en" class="muted">/ Interface language</span>
          <span class="saved" v-if="saved === 'ui_language'">{{ t('common.saved') }}</span></h2>
        <label class="radio"><input type="radio" :checked="values.ui_language === 'en'" @change="save('ui_language', 'en')" /> {{ t('settings.ui_en') }}</label>
        <label class="radio" lang="ja"><input type="radio" :checked="values.ui_language === 'ja'" @change="save('ui_language', 'ja')" /> {{ t('settings.ui_ja') }}</label>
        <label class="radio" lang="ja"><input type="radio" :checked="values.ui_language === 'ja+en'" @change="save('ui_language', 'ja+en')" /> {{ t('settings.ui_jaen') }}</label>
        <p class="muted settings-help">{{ t('settings.ui_help') }}</p>
      </section>

      <section class="card mt-2">
        <h2 class="settings-title"><span v-t="'settings.what'"></span> <span class="saved" v-if="saved === 'study_decks'">{{ t('common.saved') }}</span></h2>
        <p class="muted settings-help">{{ t('settings.what_help') }}</p>
        <div class="chip-row">
          <label v-for="d in DECKS" :key="d" :class="['chip', { on: values.study_decks.includes(d) }]">
            <input type="checkbox" :checked="values.study_decks.includes(d)" @change="toggle('study_decks', d)" />
            {{ deckName(d) }}
          </label>
        </div>

        <h3 class="settings-sub"><span v-t="'settings.types'"></span> <span class="saved" v-if="saved === 'study_types'">{{ t('common.saved') }}</span></h3>
        <div class="chip-row">
          <label :class="['chip', { on: values.study_types.includes('vocab') }]">
            <input type="checkbox" :checked="values.study_types.includes('vocab')" @change="toggle('study_types', 'vocab')" /> {{ t('type.vocab') }}
          </label>
          <label :class="['chip', { on: values.study_types.includes('kanji') }]">
            <input type="checkbox" :checked="values.study_types.includes('kanji')" @change="toggle('study_types', 'kanji')" /> {{ t('type.kanji') }}
          </label>
          <label :class="['chip', { on: values.study_types.includes('grammar') }]">
            <input type="checkbox" :checked="values.study_types.includes('grammar')" @change="toggle('study_types', 'grammar')" /> {{ t('type.grammar') }}
          </label>
        </div>

        <h3 class="settings-sub"><span v-t="'settings.per_day'"></span> <span class="saved" v-if="saved === 'new_cards_per_day'">{{ t('common.saved') }}</span></h3>
        <input type="number" min="0" max="200" :value="values.new_cards_per_day" @change="saveNumber('new_cards_per_day', $event)" style="width:6rem" />
        <span class="muted" style="margin-left:0.75rem" v-if="preview !== null">{{ t('settings.ready', { n: preview }) }}</span>
      </section>

      <section class="card mt-2">
        <h2 class="settings-title" v-t="'settings.flashcards'"></h2>

        <h3 class="settings-sub"><span v-t="'settings.front'"></span> <span class="saved" v-if="saved === 'card_front'">{{ t('common.saved') }}</span></h3>
        <label class="radio"><input type="radio" :checked="values.card_front === 'kanji'" @change="save('card_front', 'kanji')" />
          {{ t('settings.front_kanji') }} <span class="muted">{{ t('settings.front_kanji_help') }}</span></label>
        <label class="radio"><input type="radio" :checked="values.card_front === 'kanji+reading'" @change="save('card_front', 'kanji+reading')" />
          {{ t('settings.front_both') }} <span class="muted">{{ t('settings.front_both_help') }}</span></label>

        <h3 class="settings-sub"><span v-t="'settings.answer'"></span> <span class="saved" v-if="saved === 'answer_mode'">{{ t('common.saved') }}</span></h3>
        <label class="radio"><input type="radio" :checked="values.answer_mode === 'flip'" @change="save('answer_mode', 'flip')" />
          {{ t('settings.answer_flip') }}</label>
        <label class="radio"><input type="radio" :checked="values.answer_mode === 'type'" @change="save('answer_mode', 'type')" />
          {{ t('settings.answer_type') }} <span class="muted">{{ t('settings.answer_type_help') }}</span></label>
        <label class="radio"><input type="radio" :checked="values.answer_mode === 'listen'" @change="save('answer_mode', 'listen')" />
          {{ t('settings.answer_listen') }} <span class="muted">{{ t('settings.answer_listen_help') }}</span></label>

        <h3 class="settings-sub"><span v-t="'settings.furigana'"></span> <span class="muted">{{ t('settings.furigana_where') }}</span> <span class="saved" v-if="saved === 'furigana'">{{ t('common.saved') }}</span></h3>
        <label class="radio"><input type="radio" :checked="values.furigana === 'always'" @change="save('furigana', 'always')" /> {{ t('settings.furigana_always') }}</label>
        <label class="radio"><input type="radio" :checked="values.furigana === 'unknown'" @change="save('furigana', 'unknown')" />
          {{ t('settings.furigana_unknown') }} <span class="muted">{{ t('settings.furigana_unknown_help') }}</span></label>
        <label class="radio"><input type="radio" :checked="values.furigana === 'off'" @change="save('furigana', 'off')" /> {{ t('settings.furigana_off') }}</label>
      </section>
    </template>
  </div>
  `,
};
