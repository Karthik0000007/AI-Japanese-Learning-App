/**
 * static/js/views/VocabBrowser.js — Browsable, searchable vocabulary list.
 */
const VocabBrowserView = {
  name: "VocabBrowser",
  setup() {
    const { ref, watch, onMounted } = Vue;

    const items    = ref([]);
    const total    = ref(0);
    const page     = ref(1);
    const pageSize = 40;
    const search   = ref("");
    const FILTERS  = ["N5", "N4", "N3", "N2", "N1", "business"];
    const linked = VueRouter.useRoute().query.level;   // e.g. /grammar?level=keigo from the Business page
    const level    = ref(FILTERS.includes(linked) ? linked : "");
    const loading  = ref(false);
    let debounceTimer = null;

    async function load() {
      loading.value = true;
      const params = new URLSearchParams({
        page:  page.value,
        limit: pageSize,
      });
      if (search.value) params.set("search", search.value);
      // "business" is a tag deck, the rest are JLPT levels
      if (level.value)  params.set(level.value === "business" ? "tag" : "level", level.value);
      const res  = await fetch(`/api/vocab?${params}`);
      const data = await res.json();
      items.value = data.items ?? [];
      total.value = data.total ?? 0;
      loading.value = false;
    }

    function onSearchInput() {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => { page.value = 1; load(); }, 350);
    }

    watch(level, () => { page.value = 1; load(); });

    onMounted(load);

    const totalPages = () => Math.ceil(total.value / pageSize);
    const prev = () => { if (page.value > 1) { page.value--; load(); } };
    const next = () => { if (page.value < totalPages()) { page.value++; load(); } };

    return { items, total, page, search, level, loading, onSearchInput, prev, next, totalPages };
  },

  template: `
  <div>
    <h1 class="section-title">{{ t('vocab.title') }}</h1>

    <!-- Filters -->
    <div class="flex-row" style="flex-wrap:wrap; gap:0.75rem; margin-bottom:1rem">
      <input v-model="search" @input="onSearchInput" :placeholder="t('vocab.search')" style="flex:1; min-width:180px" />
      <select v-model="level" style="width:110px">
        <option value="">{{ t('filter.all_levels') }}</option>
        <option>N5</option><option>N4</option><option>N3</option><option>N2</option><option>N1</option>
        <option value="business">{{ t('filter.business') }}</option>
      </select>
      <span class="muted">{{ t('vocab.entries', { n: total }) }}</span>
    </div>

    <div v-if="loading" class="muted">{{ t('common.loading') }}</div>

    <table v-else style="width:100%; border-collapse:collapse">
      <thead>
        <tr style="border-bottom:1px solid var(--border); color:var(--muted); font-size:0.85rem; text-align:left">
          <th style="padding:0.5rem 0.4rem" v-t="'vocab.word'"></th>
          <th style="padding:0.5rem 0.4rem" v-t="'vocab.reading'"></th>
          <th style="padding:0.5rem 0.4rem" v-t="'vocab.meaning'"></th>
          <th style="padding:0.5rem 0.4rem" v-t="'vocab.pos'"></th>
          <th style="padding:0.5rem 0.4rem" v-t="'vocab.level'"></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="v in items" :key="v.id"
            style="border-bottom:1px solid var(--border); transition:background 0.1s"
            @mouseenter="$event.currentTarget.style.background='var(--surface2)'"
            @mouseleave="$event.currentTarget.style.background=''">
          <td lang="ja" style="padding:0.55rem 0.4rem; font-family:var(--font-jp); font-size:1.15rem">{{ v.word }}</td>
          <td lang="ja" style="padding:0.55rem 0.4rem; color:var(--muted)">{{ v.reading }}</td>
          <td lang="en" style="padding:0.55rem 0.4rem; font-size:0.9rem">{{ v.meaning }}</td>
          <td style="padding:0.55rem 0.4rem; font-size:0.8rem; color:var(--muted)">{{ v.part_of_speech }}</td>
          <td style="padding:0.55rem 0.4rem">
            <span v-if="v.jlpt_level" :class="['pill', 'pill-' + v.jlpt_level]">{{ v.jlpt_level }}</span>
            <span v-if="(v.tags || []).includes('business')" class="pill pill-biz" lang="ja" :title="t('vocab.business_tag')">ビジネス</span>
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="items.length === 0 && !loading" class="muted mt-2" style="text-align:center">
      <template v-if="search.trim()">{{ t('search.no_match', { q: search.trim() }) }}</template>
      <template v-else-if="level === 'business'">{{ t('vocab.no_business') }}</template>
      <template v-else-if="level">{{ t('vocab.no_level', { level }) }}</template>
      <template v-else>{{ t('vocab.none') }}</template>
    </div>

    <!-- Pagination -->
    <div class="pagination mt-2">
      <button :disabled="page <= 1" @click="prev">{{ t('page.prev') }}</button>
      <span class="muted">{{ t('page.of', { page, pages: totalPages() }) }}</span>
      <button :disabled="page >= totalPages()" @click="next">{{ t('page.next') }}</button>
    </div>
  </div>
  `,
};
