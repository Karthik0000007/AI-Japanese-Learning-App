/**
 * static/js/views/MyDeck.js — What the learner saved for the "mine" study deck.
 *
 * Sentences come from the lookup popup (select Japanese in a tutor reply or an
 * example) and from the "＋" next to example sentences; words from the "＋" in
 * the popup. Here they can be listed, heard and removed, and the deck turned
 * on or off as a study deck (like the Business deck on the Business page).
 */
const MyDeckView = {
  name: "MyDeck",
  setup() {
    const { ref, computed, onMounted } = Vue;

    const sentences = ref([]);
    const words = ref([]);
    const decks = ref([]);
    const loading = ref(true);
    const error = ref("");
    const inDeck = computed(() => decks.value.includes("mine"));

    async function load() {
      const [sentenceRes, wordRes, settingsRes] = await Promise.all([
        fetch("/api/sentences"),
        fetch("/api/vocab?tag=mine&limit=200"),
        fetch("/api/settings"),
      ]);
      if (sentenceRes.ok) sentences.value = await sentenceRes.json();
      if (wordRes.ok) words.value = (await wordRes.json()).items;
      if (settingsRes.ok) decks.value = (await settingsRes.json()).study_decks ?? [];
      loading.value = false;
    }

    async function toggleDeck() {
      error.value = "";
      const next = inDeck.value ? decks.value.filter((d) => d !== "mine") : [...decks.value, "mine"];
      if (next.length === 0) {
        error.value = t("mine.only_deck");
        return;
      }
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: "study_decks", value: next }),
      });
      if (res.ok) decks.value = next;
      else error.value = t("common.not_saved");
    }

    async function removeSentence(s) {
      if (!confirm(t("mine.confirm_delete"))) return;
      const res = await fetch(`/api/sentences/${s.id}`, { method: "DELETE" });
      if (res.ok) sentences.value = sentences.value.filter((x) => x.id !== s.id);
    }

    async function removeWord(w) {
      const res = await fetch(`/api/vocab/${w.id}/mine`, { method: "DELETE" });
      if (res.ok) words.value = words.value.filter((x) => x.id !== w.id);
    }

    const ruby = (html) => DOMPurify.sanitize(html || "", { ALLOWED_TAGS: ["ruby", "rt", "rp"], ALLOWED_ATTR: [] });
    const shortDate = (iso) => (iso ? iso.slice(5, 10).replace("-", "/") : "");

    onMounted(load);
    return { sentences, words, loading, error, inDeck, toggleDeck, removeSentence, removeWord, ruby, shortDate, playJapanese };
  },

  template: `
  <div style="max-width:820px; margin:0 auto">
    <h1 class="section-title">{{ t('mine.title') }}</h1>

    <div class="card mb-1">
      <div class="flex-row" style="justify-content:space-between; flex-wrap:wrap; gap:0.75rem">
        <div>
          <b v-t="'mine.deck'"></b>
          <span class="muted" style="font-size:0.9rem">{{ t('mine.how') }}</span>
        </div>
        <div class="flex-row" style="gap:0.5rem">
          <button :class="inDeck ? 'btn-outline' : 'btn-good'" @click="toggleDeck">
            {{ t(inDeck ? 'biz.remove' : 'biz.add') }}
          </button>
          <router-link v-if="inDeck" to="/flashcards" class="btn-good" style="text-decoration:none; padding:0.45rem 0.9rem">{{ t('biz.study') }}</router-link>
        </div>
      </div>
      <p v-if="error" class="mt-1" style="color:var(--warn)">{{ error }}</p>
    </div>

    <div v-if="loading" class="muted">{{ t('common.loading') }}</div>
    <template v-else>
      <h2 class="mt-2">{{ t('mine.sentences', { n: sentences.length }) }}</h2>
      <p v-if="!sentences.length" class="muted">{{ t('mine.no_sentences') }}</p>
      <div v-for="s in sentences" :key="s.id" class="card mine-row">
        <div class="example-jp" lang="ja" data-lookup="example">
          <span v-html="ruby(s.ruby)"></span>
          <button class="btn-mini" @click="playJapanese(s.jp)" :title="t('audio.listen')">🔊</button>
        </div>
        <div class="example-en muted" v-if="s.en">{{ s.en }}</div>
        <div class="flex-row muted" style="font-size:0.8rem; gap:0.75rem">
          <span>{{ t('mine.from_' + s.source) }}</span>
          <span>{{ s.due_date ? t('mine.due', { date: shortDate(s.due_date) }) : t('mine.not_studied') }}</span>
          <span style="flex:1"></span>
          <button class="btn-mini" @click="removeSentence(s)" :title="t('mine.delete')">🗑</button>
        </div>
      </div>

      <h2 class="mt-2">{{ t('mine.words', { n: words.length }) }}</h2>
      <p v-if="!words.length" class="muted">{{ t('mine.no_words_saved') }}</p>
      <table v-else class="mine-words">
        <tr v-for="w in words" :key="w.id">
          <td lang="ja" style="font-family:var(--font-jp); font-size:1.1rem">{{ w.word }}</td>
          <td lang="ja" class="muted">{{ w.reading !== w.word ? w.reading : '' }}</td>
          <td>{{ w.meaning }}</td>
          <td><span v-if="w.jlpt_level" :class="'pill pill-' + w.jlpt_level">{{ w.jlpt_level }}</span></td>
          <td><button class="btn-mini" @click="removeWord(w)" :title="t('mine.remove_word')">✕</button></td>
        </tr>
      </table>
    </template>
  </div>
  `,
};
