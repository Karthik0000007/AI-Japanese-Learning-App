/**
 * static/js/views/GrammarBrowser.js — Browse and search grammar points (/api/grammar).
 * Click a point to see its formation, notes and example sentences.
 */
const GrammarBrowserView = {
  name: "GrammarBrowser",
  setup() {
    const { ref, onMounted } = Vue;

    const items = ref([]);
    const total = ref(0);
    const search = ref("");
    const FILTERS = ["N5", "N4", "N3", "N2", "N1", "keigo", "business"];
    const linked = VueRouter.useRoute().query.level;   // e.g. /grammar?level=keigo from the Business page
    const level = ref(FILTERS.includes(linked) ? linked : "");
    const loading = ref(false);
    const open = ref(null);          // slug of the expanded point
    const furigana = ref(true);
    const audio = ref(null);
    const services = ref(null);
    const ttsOff = () => services.value?.tts === false;
    let debounce = null;

    async function load() {
      loading.value = true;
      const params = new URLSearchParams({ limit: "200" });
      // The filter is a JLPT level (N3) or a category (keigo, business)
      if (["keigo", "business"].includes(level.value)) params.set("category", level.value);
      else if (level.value) params.set("level", level.value);
      if (search.value.trim()) params.set("search", search.value.trim());
      const res = await fetch(`/api/grammar?${params}`);
      const data = await res.json();
      items.value = data.items ?? [];
      total.value = data.total ?? 0;
      loading.value = false;
    }

    function onSearchInput() {
      clearTimeout(debounce);
      debounce = setTimeout(load, 300);
    }

    const toggle = (slug) => { open.value = open.value === slug ? null : slug; };
    const sentence = (ex) =>
      DOMPurify.sanitize(furigana.value && ex.ruby ? ex.ruby : ex.jp, { ALLOWED_TAGS: ["ruby", "rt", "rp"], ALLOWED_ATTR: [] });

    async function speak(text) {
      if (ttsOff()) return;
      const res = await fetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) return;
      if (audio.value) audio.value.pause();
      audio.value = new Audio(URL.createObjectURL(await res.blob()));
      audio.value.play().catch(() => {});
    }

    onMounted(() => {
      fetchServiceStatus().then((s) => { services.value = s; });
      load();
    });
    return { items, total, search, level, loading, open, furigana, ttsOff, services,
             load, onSearchInput, toggle, sentence, speak };
  },

  template: `
  <div>
    <h1 class="section-title">{{ t('grammar.title') }}</h1>
    <div class="flex-row mt-1" style="gap:0.75rem; flex-wrap:wrap">
      <input v-model="search" @input="onSearchInput" :placeholder="t('grammar.search')" lang="ja" style="flex:1; min-width:200px" />
      <select v-model="level" @change="load" style="width:auto">
        <option value="">{{ t('filter.all_levels') }}</option>
        <option v-for="l in ['N5','N4','N3','N2','N1']" :key="l" :value="l">{{ l }}</option>
        <option value="keigo">{{ t('filter.keigo') }}</option>
        <option value="business">{{ t('filter.phrases') }}</option>
      </select>
      <label class="radio" style="display:inline"><input type="checkbox" v-model="furigana" /> {{ t('grammar.furigana') }}</label>
      <span class="muted">{{ t('grammar.count', { n: total }) }}</span>
    </div>

    <div class="mt-2" style="display:flex; flex-direction:column; gap:0.5rem">
      <div v-for="g in items" :key="g.slug" class="card grammar-row">
        <div class="flex-row" style="cursor:pointer; gap:0.75rem" @click="toggle(g.slug)">
          <span v-if="g.level" :class="['pill', 'pill-' + g.level]">{{ g.level }}</span>
          <span v-else class="pill pill-biz" lang="ja">{{ g.category === 'keigo' ? '敬語' : 'ビジネス' }}</span>
          <span class="grammar-pattern" style="font-size:1.15rem" lang="ja">{{ g.pattern }}</span>
          <span class="muted" style="flex:1">{{ g.meaning_en }}</span>
          <span class="muted">{{ open === g.slug ? '▲' : '▼' }}</span>
        </div>
        <div v-if="open === g.slug" class="mt-1">
          <div class="grammar-notes">
            <div><span class="muted" v-t="'grammar.form'"></span> <span lang="ja">{{ g.formation }}</span></div>
            <div><span class="muted" v-t="'grammar.note'"></span> {{ g.nuance }}</div>
            <div><span class="muted" v-t="'grammar.style'"></span> {{ g.style }}</div>
          </div>
          <div v-for="(ex, i) in g.examples" :key="i" class="example mt-1" data-lookup="example">
            <div class="example-jp" lang="ja">
              <span v-html="sentence(ex)"></span>
              <button class="btn-mini" @click="speak(ex.jp)" :disabled="ttsOff()" :title="t('audio.listen')">🔊</button>
              <save-sentence :jp="ex.jp" :en="ex.en"></save-sentence>
            </div>
            <div class="example-en muted">{{ ex.en }} <span v-if="ex.hint" lang="ja">· {{ ex.hint }}</span></div>
          </div>
          <router-link class="btn-secondary mt-1" style="display:inline-block"
                       :to="{ path: '/tutor', query: { mode: 'EXPLAIN', grammar: g.slug, pattern: g.pattern } }">
            {{ t('grammar.explain') }}
          </router-link>
        </div>
      </div>
    </div>

    <div v-if="items.length === 0 && !loading" class="muted mt-2" style="text-align:center">
      <template v-if="search.trim()">{{ t('search.no_match', { q: search.trim() }) }}</template>
      <template v-else-if="level">{{ t('grammar.no_level', { level }) }}</template>
      <template v-else>{{ t('grammar.none') }}</template>
    </div>
  </div>
  `,
};
