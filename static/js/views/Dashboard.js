/**
 * static/js/views/Dashboard.js — Home screen with due-count, streak.
 */
const DashboardView = {
  name: "Dashboard",
  setup() {
    const { ref, onMounted } = Vue;

    const due     = ref(0);
    const newCards = ref(0);
    const streak  = ref(0);
    const levels  = ref([]);
    const decks   = ref([]);
    const loading = ref(true);

    async function load() {
      loading.value = true;
      try {
        // GET /api/cards/new is a read-only preview: it does not use up the daily quota.
        const [dueRes, progressRes, newRes, settingsRes] = await Promise.all([
          fetch("/api/cards/due"),
          fetch("/api/progress"),
          fetch("/api/cards/new"),
          fetch("/api/settings"),
        ]);
        decks.value = (await settingsRes.json()).study_decks ?? [];
        const dueData = await dueRes.json();
        const prog    = await progressRes.json();
        const newData = await newRes.json();
        due.value      = dueData.length;
        newCards.value = newData.length;
        streak.value   = prog.streak_days ?? 0;
        // "mastered" = mature cards; compare with every item at that level, not only
        // the ones seen so far, so a fresh install shows 0 / 248 rather than 0 / 0.
        // Levels with no items in this database are hidden.
        levels.value  = (prog.level_stats ?? [])
          .filter((s) => s.total > 0)
          .map((s) => ({ level: s.level, mastered_count: s.mature, total_count: s.total }));
      } finally {
        loading.value = false;
      }
    }

    onMounted(load);

    function levelClass(level) {
      return `pill-${level}`;
    }

    function pct(stat) {
      const total = stat.total_count || 1;
      return Math.min(100, Math.round((stat.mastered_count / total) * 100));
    }

    const canReview = () => due.value + newCards.value > 0;

    const deckLabel = (d) => (["business", "mine"].includes(d) ? t("deck." + d) : d);

    return { due, newCards, streak, levels, decks, loading, levelClass, pct, canReview, deckLabel };
  },

  template: `
  <div>
    <h1 class="section-title">{{ t('dash.title') }}</h1>

    <div v-if="loading" class="muted">{{ t('common.loading') }}</div>

    <template v-else>
      <!-- Stats row -->
      <div class="grid-3 mt-2">
        <div class="card" style="text-align:center">
          <div style="font-size:2.5rem;font-weight:700;color:#6c63ff">{{ due }}</div>
          <div class="muted" v-t="'dash.due'"></div>
        </div>
        <div class="card" style="text-align:center">
          <div style="font-size:2.5rem;font-weight:700;color:#4caf50">{{ newCards }}</div>
          <div class="muted" v-t="'dash.new'"></div>
        </div>
        <div class="card" style="text-align:center">
          <div style="font-size:2.5rem;font-weight:700;color:#ff9800">{{ streak }} 🔥</div>
          <div class="muted" v-t="'dash.streak'"></div>
        </div>
      </div>

      <p class="muted mt-2" style="font-size:0.9rem">
        {{ t('dash.studying') }}
        <span v-for="d in decks" :key="d" :class="['pill', 'pill-' + d]" style="margin-right:0.3rem">{{ deckLabel(d) }}</span>
        &nbsp;<router-link to="/settings">{{ t('common.change') }}</router-link>
      </p>

      <!-- JLPT level progress -->
      <h2 class="section-title mt-3" v-t="'dash.levels'"></h2>
      <div style="display:flex;flex-direction:column;gap:0.75rem">
        <div v-for="stat in levels" :key="stat.level" class="card">
          <div class="flex-row">
            <span :class="['pill', 'pill-' + stat.level]">{{ stat.level }}</span>
            <span style="flex:1; padding:0 0.75rem">
              <div class="progress-bar-wrap">
                <div class="progress-bar-fill" :style="{width: pct(stat) + '%'}"></div>
              </div>
            </span>
            <span class="muted" style="font-size:0.85rem; white-space:nowrap">
              {{ t('dash.mastered', { n: stat.mastered_count, total: stat.total_count }) }}
            </span>
          </div>
        </div>
        <div v-if="levels.length === 0" class="muted">{{ t('dash.empty') }}</div>
      </div>

      <!-- Quick actions -->
      <div class="flex-row mt-3" style="gap:1rem; flex-wrap:wrap">
        <button class="btn-good" @click="$router.push('/flashcards')" :disabled="!canReview()"
                style="font-size:1rem;padding:0.7rem 1.8rem">
          {{ t('dash.start', { due, new: newCards }) }}
        </button>
        <button @click="$router.push('/tutor')" style="background:var(--surface2);color:var(--text);border:1px solid var(--border);font-size:1rem;padding:0.7rem 1.8rem">
          {{ t('dash.tutor') }}
        </button>
      </div>
    </template>
  </div>
  `,
};
