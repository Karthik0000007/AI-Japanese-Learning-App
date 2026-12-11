/**
 * static/js/views/Business.js — The Business Japanese hub.
 *
 * Puts together what is spread over the app: the Business study deck (keigo,
 * set phrases and business words, chosen in the study settings), the pages
 * that list them, and the tutor's role-play scenarios and email review.
 */
const BusinessView = {
  name: "Business",
  setup() {
    const { ref, computed, onMounted } = Vue;

    const counts = ref({ keigo: null, phrases: null, words: null });
    const scenarios = ref([]);
    const decks = ref([]);
    const types = ref([]);
    const services = ref(null);
    const error = ref("");
    const inDeck = computed(() => decks.value.includes("business"));

    const total = async (url) => {
      const res = await fetch(url);
      return res.ok ? (await res.json()).total : null;
    };

    async function load() {
      fetchServiceStatus().then((s) => { services.value = s; });   // can be slow when Ollama is off
      const [keigo, phrases, words, scenarioRes, settingsRes] = await Promise.all([
        total("/api/grammar?category=keigo&limit=1"),
        total("/api/grammar?category=business&limit=1"),
        total("/api/vocab?tag=business&limit=1"),
        fetch("/api/tutor/scenarios"),
        fetch("/api/settings"),
      ]);
      counts.value = { keigo, phrases, words };
      if (scenarioRes.ok) scenarios.value = await scenarioRes.json();
      if (settingsRes.ok) {
        const settings = await settingsRes.json();
        decks.value = settings.study_decks ?? [];
        types.value = settings.study_types ?? [];
      }
    }

    // Add the Business deck to the study decks, or take it out (at least one deck must stay)
    async function toggleDeck() {
      error.value = "";
      const next = inDeck.value ? decks.value.filter((d) => d !== "business") : [...decks.value, "business"];
      if (next.length === 0) {
        error.value = t("biz.only_deck");
        return;
      }
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: "study_decks", value: next }),
      });
      if (res.ok) decks.value = next;
      else error.value = (await res.json()).detail ?? t("common.not_saved");
    }

    onMounted(load);
    return { counts, scenarios, decks, types, services, error, inDeck, toggleDeck };
  },

  template: `
  <div style="max-width:820px; margin:0 auto">
    <h1 class="section-title">{{ t('biz.title') }}</h1>

    <!-- The study deck -->
    <div class="card mb-1">
      <div class="flex-row" style="justify-content:space-between; flex-wrap:wrap; gap:0.75rem">
        <div>
          <b v-t="'biz.deck'"></b>
          <span class="muted" style="font-size:0.9rem">{{ t('biz.deck_help') }}</span>
        </div>
        <div class="flex-row" style="gap:0.5rem">
          <button :class="inDeck ? 'btn-outline' : 'btn-good'" @click="toggleDeck">
            {{ t(inDeck ? 'biz.remove' : 'biz.add') }}
          </button>
          <router-link v-if="inDeck" to="/flashcards" class="btn-good" style="text-decoration:none; padding:0.45rem 0.9rem">{{ t('biz.study') }}</router-link>
        </div>
      </div>
      <p v-if="inDeck" class="muted mt-1" style="font-size:0.85rem">
        {{ t('biz.in_decks', { others: decks.filter(d => d !== 'business').join(', ') || t('biz.no_other') }) }}
        <router-link v-if="!types.includes('grammar')" to="/settings">{{ t('biz.need_grammar') }}</router-link>
      </p>
      <p v-if="error" class="mt-1" style="color:var(--err)">{{ error }}</p>
    </div>

    <!-- What is in it -->
    <div class="biz-grid mb-1">
      <router-link to="/grammar?level=keigo" class="card biz-tile">
        <div class="biz-count">{{ counts.keigo ?? '…' }}</div>
        <div><b v-t="'biz.keigo'"></b></div>
        <div class="muted" style="font-size:0.85rem" lang="ja">{{ t('biz.keigo_help') }}</div>
      </router-link>
      <router-link to="/grammar?level=business" class="card biz-tile">
        <div class="biz-count">{{ counts.phrases ?? '…' }}</div>
        <div><b v-t="'biz.phrases'"></b></div>
        <div class="muted" style="font-size:0.85rem">{{ t('biz.phrases_help') }}</div>
      </router-link>
      <router-link to="/vocab?level=business" class="card biz-tile">
        <div class="biz-count">{{ counts.words ?? '…' }}</div>
        <div><b v-t="'biz.words'"></b></div>
        <div class="muted" style="font-size:0.85rem" lang="ja">{{ t('biz.words_help') }}</div>
      </router-link>
    </div>

    <!-- Practise with the tutor -->
    <h2 class="settings-title mt-2" v-t="'biz.practise'"></h2>
    <service-notice :status="services" :show="['tutor']"></service-notice>
    <div class="card mb-1">
      <div v-for="s in scenarios" :key="s.id" class="biz-scenario">
        <div style="flex:1">
          <b lang="ja">{{ s.title_ja }}</b> <span class="muted">({{ s.title }})</span>
          <div class="muted" style="font-size:0.85rem">{{ t('biz.goal', { goal: s.goal }) }}</div>
        </div>
        <router-link :to="'/tutor?mode=ROLEPLAY&scenario=' + s.id" class="btn-outline">{{ t('biz.roleplay') }}</router-link>
      </div>
      <div class="biz-scenario">
        <div style="flex:1">
          <b v-t="'biz.email'"></b>
          <div class="muted" style="font-size:0.85rem">{{ t('biz.email_help') }}</div>
        </div>
        <router-link to="/tutor?mode=EMAIL_REVIEW" class="btn-outline">{{ t('biz.review') }}</router-link>
      </div>
    </div>
    <p class="muted" style="font-size:0.8rem">{{ t('biz.warning') }}</p>
  </div>
  `,
};
