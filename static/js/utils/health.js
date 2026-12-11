/**
 * static/js/utils/health.js — Which optional services are available, and a banner
 * that explains how to turn on the ones that are not.
 *
 * Views call fetchServiceStatus() on load, disable the buttons of any service
 * that is `false`, and show <service-notice :status="..." :show="[...]">.
 */

// How to enable each optional service. Shown in the banner as plain text (i18n keys, utils/i18n.js).
const SERVICE_HELP = {
  tutor: {
    name: () => t("health.tutor"),
    command: "docker compose --profile ai up",
    note: (s) => t("service.tutor_note", { model: s.ollamaModel || "qwen2.5:3b" }),
  },
  speech: {
    name: () => t("health.speech"),
    command: "pip install -r requirements-speech.txt",
    note: () => t("service.speech_note"),
  },
  tts: {
    name: () => t("health.tts"),
    command: "pip install -r requirements-tts.txt",
    note: () => t("service.tts_note"),
  },
};

/**
 * Returns { db, tutor, speech, tts, ollamaModel } with true/false per service.
 * If the health endpoint cannot be reached, every service is reported as false.
 */
async function fetchServiceStatus() {
  try {
    const res = await fetch("/api/health");
    if (!res.ok) throw new Error(`health returned ${res.status}`);
    const data = await res.json();
    return {
      db: data.db === "ok",
      tutor: data.ollama === "ok",
      speech: data.whisper === "ok",
      tts: (data.tts ?? data.piper) === "ok",  // "piper" is the old name
      ollamaModel: data.ollama_model || "",
    };
  } catch {
    return { db: false, tutor: false, speech: false, tts: false, ollamaModel: "" };
  }
}

/** Banner listing the unavailable services among `show`. Renders nothing while status is unknown. */
const ServiceNotice = {
  name: "ServiceNotice",
  props: {
    status: { type: Object, default: null },  // result of fetchServiceStatus(), or null while loading
    show: { type: Array, required: true },    // e.g. ["tutor", "speech", "tts"]
  },
  computed: {
    missing() {
      if (!this.status) return [];
      return this.show
        .filter((key) => this.status[key] === false)
        .map((key) => ({
          key,
          command: SERVICE_HELP[key].command,
          name: SERVICE_HELP[key].name(),
          note: SERVICE_HELP[key].note(this.status),
        }));
    },
  },
  template: `
    <div v-if="missing.length" class="service-banner" role="status">
      <div v-for="s in missing" :key="s.key" class="service-banner-row">
        <b>{{ t('service.off', { name: s.name }) }}</b>
        {{ t('service.enable') }} <code>{{ s.command }}</code>. <span class="muted">{{ s.note }}</span>
      </div>
    </div>
  `,
};
