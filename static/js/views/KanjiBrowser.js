/**
 * static/js/views/KanjiBrowser.js — Grid of kanji tiles with modal detail view.
 */
const KanjiBrowserView = {
  name: "KanjiBrowser",
  setup() {
    const { ref, watch, onMounted } = Vue;

    const items    = ref([]);
    const total    = ref(0);
    const page     = ref(1);
    const pageSize = 80;
    const search   = ref("");
    const level    = ref("");
    const loading  = ref(false);
    const selected = ref(null);  // modal
    let debounce   = null;
    const services = ref(null);  // utils/health.js; null until /api/health answers
    const ttsOff   = () => services.value?.tts === false;

    async function load() {
      loading.value = true;
      const p = new URLSearchParams({ page: page.value, limit: pageSize });
      if (search.value) p.set("search", search.value);
      if (level.value)  p.set("level",  level.value);
      const res  = await fetch(`/api/kanji?${p}`);
      const data = await res.json();
      items.value = data.items ?? [];
      total.value = data.total ?? 0;
      loading.value = false;
    }

    function onSearchInput() {
      clearTimeout(debounce);
      debounce = setTimeout(() => { page.value = 1; load(); }, 350);
    }

    watch(level, () => { page.value = 1; load(); });
    onMounted(() => {
      load();
      fetchServiceStatus().then((s) => { services.value = s; });
    });

    const totalPages = () => Math.ceil(total.value / pageSize);
    const prev = () => { if (page.value > 1) { page.value--; load(); } };
    const next = () => { if (page.value < totalPages()) { page.value++; load(); } };

    function openModal(k) { selected.value = k; }
    function closeModal()  { selected.value = null; }

    async function playTTS(kanji) {
      if (ttsOff()) return;
      const text = firstReadableKanjiText(kanji);
      if (!text) {
        console.error("No readable text available for kanji TTS");
        return;
      }

      try {
        const res = await fetch("/api/tts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
        });
        if (!res.ok) {
          console.error("TTS request failed:", res.status, res.statusText);
          return;
        }
        const blob = await res.blob();
        if (!blob || blob.size === 0) {
          console.error("TTS returned empty blob");
          return;
        }
        const audio = new Audio(URL.createObjectURL(blob));
        audio.onerror = () => console.error("Audio playback error");
        audio.play().catch(err => console.error("Audio play failed:", err));
      } catch (err) {
        console.error("TTS error:", err);
      }
    }

    return {
      items, total, page, search, level, loading, selected,
      onSearchInput, prev, next, totalPages, openModal, closeModal, playTTS,
      services, ttsOff,
    };
  },

  template: `
  <div>
    <h1 class="section-title">{{ t('kanji.title') }}</h1>

    <div class="flex-row" style="flex-wrap:wrap; gap:0.75rem; margin-bottom:1rem">
      <input v-model="search" @input="onSearchInput" :placeholder="t('kanji.search')" style="flex:1; min-width:160px" />
      <select v-model="level" style="width:110px">
        <option value="">{{ t('filter.all_levels') }}</option>
        <option>N5</option><option>N4</option><option>N3</option><option>N2</option><option>N1</option>
      </select>
      <span class="muted">{{ t('kanji.count', { n: total }) }}</span>
    </div>

    <div v-if="loading" class="muted">{{ t('common.loading') }}</div>

    <div v-else class="kanji-grid">
      <div v-for="k in items" :key="k.id" class="kanji-tile" @click="openModal(k)">
        <div class="kanji-char" lang="ja">{{ k.character }}</div>
        <div class="kanji-meaning">{{ (k.meaning ?? []).slice(0,2).join(', ') }}</div>
        <div style="margin-top:0.3rem">
          <span v-if="k.jlpt_level" :class="['pill', 'pill-' + k.jlpt_level]" style="font-size:0.69rem">{{ k.jlpt_level }}</span>
        </div>
      </div>
    </div>

    <div v-if="items.length === 0 && !loading" class="muted mt-2" style="text-align:center">
      <template v-if="search.trim()">{{ t('search.no_match', { q: search.trim() }) }}</template>
      <template v-else-if="level">{{ t('kanji.no_level', { level }) }}</template>
      <template v-else>{{ t('kanji.none') }}</template>
    </div>

    <div class="pagination mt-2">
      <button :disabled="page <= 1" @click="prev">{{ t('page.prev') }}</button>
      <span class="muted">{{ t('page.of', { page, pages: totalPages() }) }}</span>
      <button :disabled="page >= totalPages()" @click="next">{{ t('page.next') }}</button>
    </div>

    <!-- Modal -->
    <div v-if="selected" class="modal-overlay" @click.self="closeModal">
      <div class="modal-box">
        <div class="flex-row" style="justify-content:space-between; align-items:flex-start">
          <div class="modal-kanji" lang="ja">{{ selected.character }}</div>
          <button @click="playTTS(selected)" :disabled="ttsOff()"
                  :title="ttsOff() ? t('audio.off') : t('audio.listen')"
                  style="background:var(--surface2);color:var(--text);border:1px solid var(--border)">🔊</button>
        </div>
        <service-notice class="mt-1" :status="services" :show="['tts']"></service-notice>
        <div class="mt-1">
          <span v-if="selected.jlpt_level" :class="['pill', 'pill-' + selected.jlpt_level]">{{ selected.jlpt_level }}</span>
          <span class="muted" style="margin-left:0.5rem; font-size:0.85rem">{{ t('kanji.strokes', { n: selected.stroke_count }) }}</span>
        </div>
        <div class="mt-2">
          <p><span class="muted" v-t="'kanji.on'"></span> <span lang="ja">{{ (selected.on_yomi ?? []).join('、') || '—' }}</span></p>
          <p><span class="muted" v-t="'kanji.kun'"></span> <span lang="ja">{{ (selected.kun_yomi ?? []).join('、') || '—' }}</span></p>
          <p class="mt-1"><span class="muted" v-t="'kanji.meaning'"></span> {{ (selected.meaning ?? []).join('; ') }}</p>
          <p v-if="selected.example_word" class="mt-1">
            <span class="muted" v-t="'kanji.example'"></span>
            <span lang="ja" style="font-family:var(--font-jp)">{{ selected.example_word }}</span>
          </p>
        </div>
        <button @click="closeModal" class="mt-2" style="background:var(--surface2);color:var(--text);border:1px solid var(--border);width:100%">{{ t('common.close') }}</button>
      </div>
    </div>
  </div>
  `,
};
