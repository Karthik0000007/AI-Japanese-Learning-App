/**
 * static/js/app.js — Vue 3 application bootstrap + router.
 */
const { createApp, ref, reactive, onMounted } = Vue;
const { createRouter, createWebHistory } = VueRouter;

// ── Router ────────────────────────────────────────────────────────────────────
const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/",           component: DashboardView },
    { path: "/flashcards", component: FlashcardsView },
    { path: "/vocab",      component: VocabBrowserView },
    { path: "/kanji",      component: KanjiBrowserView },
    { path: "/grammar",    component: GrammarBrowserView },
    { path: "/business",   component: BusinessView },
    { path: "/mine",       component: MyDeckView },
    { path: "/tutor",      component: TutorView },
    { path: "/progress",   component: ProgressView },
    { path: "/settings",   component: SettingsView },
  ],
});

// ── Root component ─────────────────────────────────────────────────────────────
const App = {
  setup() {
    const loading     = ref(true);
    const fatalError  = ref(false);
    const health      = reactive({ db: false, tutor: false, speech: false, tts: false });

    async function fetchHealth() {
      // fetchServiceStatus (utils/health.js) turns "ok"/"unavailable" into true/false
      Object.assign(health, await fetchServiceStatus());
      fatalError.value = !health.db;
      loading.value = false;
    }

    onMounted(() => {
      fetchHealth();
      // Refresh health indicator every 30 s
      setInterval(fetchHealth, 30_000);
    });

    return { loading, fatalError, health };
  },

  template: document.getElementById("app").innerHTML,
};

// ── Mount ──────────────────────────────────────────────────────────────────────
// The UI text (utils/i18n.js) is loaded first, so the first screen is already in the right language.
loadI18n().then(() => {
  const app = createApp(App)
    .component("service-notice", ServiceNotice)  // banner from utils/health.js
    .component("lookup-popup", LookupPopup)      // utils/lookup.js
    .component("save-sentence", SaveSentence)    // "＋" next to example sentences
    .directive("t", vT)                           // v-t="'key'": translated label
    .use(router);
  app.config.globalProperties.t = t;              // {{ t('key') }} in every template
  app.config.globalProperties.tHint = tHint;
  app.mount("#app");
});
