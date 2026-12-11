/**
 * static/js/views/Tutor.js — AI Tutor with SSE streaming, mode selector, and speech features.
 *
 * The server keeps no conversation: every message is sent with the last few turns
 * (history), so QUIZ and READ can grade answers. Replies stream in as plain text;
 * when a reply is complete, /api/furigana adds furigana as the learner's setting says.
 * Finished Japanese sentences are read aloud one by one while the reply streams.
 * Business Japanese: ROLEPLAY (a scenario from /api/tutor/scenarios), EMAIL_REVIEW,
 * and CORRECT with a target politeness. /tutor?mode=ROLEPLAY&scenario=<id> opens one.
 */
const HISTORY_MESSAGES = 10;   // matches MAX_HISTORY_MESSAGES in core/tutor.py
// The "Start" button sends this when the box is empty (i18n key, in the interface language)
const STARTERS = { TEACH: "tutor.start_TEACH", QUIZ: "tutor.start_QUIZ", READ: "tutor.start_READ" };
const TutorView = {
  name: "Tutor",
  setup() {
    const { ref, computed, watch, nextTick, onMounted, onUnmounted } = Vue;
    const route = VueRouter.useRoute();

    const modes = ["TEACH", "QUIZ", "EXPLAIN", "CORRECT", "READ", "CHAT", "ROLEPLAY", "EMAIL_REVIEW"];
    const mode = ref("CHAT");
    const level = ref("");          // from the study settings (GET /api/tutor/level)
    const grammarSlug = ref(null);  // set by "Explain with tutor" on the grammar page
    const scenarios = ref([]);      // GET /api/tutor/scenarios
    const scenario = ref("");       // ROLEPLAY: the chosen scenario id
    const politeness = ref("");     // CORRECT: "", "casual", "polite" or "business"
    const currentScenario = computed(() => scenarios.value.find((s) => s.id === scenario.value));
    const multiline = computed(() => mode.value === "EMAIL_REVIEW");
    // Choosing another scenario starts a new conversation (not the first choice, on load)
    watch(scenario, (now, before) => { if (before) newConversation(); });
    // A role-play or an email review has its own context: switching into or out of one
    // starts a new conversation, so the model does not mix them up
    const OWN_CONTEXT = ["ROLEPLAY", "EMAIL_REVIEW"];
    watch(mode, (now, before) => {
      if (OWN_CONTEXT.includes(now) || OWN_CONTEXT.includes(before)) newConversation();
    });
    const messages = ref([]);
    const input = ref("");
    const transcribedText = ref(""); // Transcription result awaiting confirmation
    const busy = ref(false);
    const isRecording = ref(false);
    const isTranscribing = ref(false);
    const chatEl = ref(null);

    // Optional services (utils/health.js). null until /api/health answers.
    const services = ref(null);
    const tutorOff = () => services.value?.tutor === false;
    const speechOff = () => services.value?.speech === false;
    const ttsOff = () => services.value?.tts === false;

    // Audio/Microphone state
    let mediaRecorder = null;
    let audioChunks = [];
    let audioContext = null;
    let analyser = null;
    let animationFrameId = null;

    // Audio playback queue
    const audioQueue = ref([]);
    const audioMuted = ref(false);
    const audioPlaying = ref(false);

    function closeES() {
      // SSE is handled via fetch body streaming, no EventSource needed
    }

    function scrollBottom() {
      nextTick(() => {
        if (chatEl.value) chatEl.value.scrollTop = chatEl.value.scrollHeight;
      });
    }

    // Replies are plain text; the only markup is the server's furigana and **bold**.
    function sanitize(html) {
      return DOMPurify.sanitize(html, { ALLOWED_TAGS: ["ruby", "rb", "rt", "rp", "b"], ALLOWED_ATTR: [] });
    }

    async function addFurigana(msg) {
      try {
        const res = await fetch("/api/furigana", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: msg.text }),
        });
        if (!res.ok) return;              // keep the plain text
        const { html } = await res.json();
        msg.html = sanitize(html.replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>"));
      } catch (e) { /* keep the plain text */ }
    }

    // ─── Speech-to-Text (Microphone) ─────────────────────────────────────────

    async function startRecording() {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
        alert(t("tutor.no_mic"));
        return;
      }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        audioContext = new (window.AudioContext || window.webkitAudioContext)();
        analyser = audioContext.createAnalyser();
        const source = audioContext.createMediaStreamSource(stream);
        source.connect(analyser);

        const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
          ? "audio/webm;codecs=opus"
          : undefined;
        mediaRecorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
        audioChunks = [];

        mediaRecorder.ondataavailable = (e) => audioChunks.push(e.data);
        mediaRecorder.start();

        isRecording.value = true;

        // Animate waveform (optional visual feedback)
        animateWaveform();
      } catch (err) {
        alert(t("tutor.mic_denied", { error: err.message }));
      }
    }

    async function stopRecording() {
      if (!mediaRecorder) return;

      isRecording.value = false;
      mediaRecorder.stop();

      mediaRecorder.onstop = async () => {
        const blobType = mediaRecorder.mimeType || "audio/webm";
        const blob = new Blob(audioChunks, { type: blobType });
        await sendAudioToSpeechAPI(blob);
        // Stop audio stream
        mediaRecorder.stream.getTracks().forEach((t) => t.stop());
      };
    }

    async function sendAudioToSpeechAPI(audioBlob) {
      isTranscribing.value = true;
      try {
        const formData = new FormData();
        const ext = audioBlob.type.includes("webm") ? "webm" : "wav";
        formData.append("audio", audioBlob, `audio.${ext}`);

        const res = await fetch("/api/speech-to-text", {
          method: "POST",
          body: formData,
        });

        if (!res.ok) {
          alert(t("tutor.stt_failed"));
          return;
        }

        const data = await res.json();
        transcribedText.value = data.text; // Show in UI for user review
      } catch (err) {
        alert(t("tutor.stt_error", { error: err.message }));
      } finally {
        isTranscribing.value = false;
      }
    }

    function confirmTranscription() {
      if (transcribedText.value.trim()) {
        input.value = [input.value, transcribedText.value].filter(Boolean).join(" ").trim();
        transcribedText.value = "";
      }
    }

    function reRecord() {
      transcribedText.value = "";
    }

    function animateWaveform() {
      if (!isRecording.value || !analyser) return;

      const dataArray = new Uint8Array(analyser.frequencyBinCount);
      analyser.getByteFrequencyData(dataArray);

      // Optional: update UI with waveform visualization
      // For now, just animate the recording state

      animationFrameId = requestAnimationFrame(animateWaveform);
    }

    // ─── TTS Audio Queue Processing ──────────────────────────────────────────

    async function processAudioQueue() {
      if (audioPlaying.value || audioQueue.value.length === 0 || audioMuted.value || ttsOff()) return;

      audioPlaying.value = true;
      const item = audioQueue.value.shift();

      if (item.language !== "ja") {
        // Skip non-Japanese audio
        audioPlaying.value = false;
        if (audioQueue.value.length > 0) {
          processAudioQueue();
        }
        return;
      }

      try {
        // Synthesize audio for Japanese text
        const res = await fetch("/api/tts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: item.text }),
        });

        if (res.ok) {
          const blob = await res.blob();
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);

          audio.onended = () => {
            URL.revokeObjectURL(url);
            audioPlaying.value = false;
            if (audioQueue.value.length > 0) {
              processAudioQueue();
            }
          };

          audio.onerror = () => {
            URL.revokeObjectURL(url);
            audioPlaying.value = false;
            if (audioQueue.value.length > 0) {
              processAudioQueue();
            }
          };

          audio.play().catch(() => {
            audioPlaying.value = false;
            if (audioQueue.value.length > 0) {
              processAudioQueue();
            }
          });
        } else {
          audioPlaying.value = false;
          if (audioQueue.value.length > 0) {
            processAudioQueue();
          }
        }
      } catch (err) {
        console.error("TTS error:", err);
        audioPlaying.value = false;
        if (audioQueue.value.length > 0) {
          processAudioQueue();
        }
      }
    }

    // ─── Tutor Chat ──────────────────────────────────────────────────────────

    // The last turns, in Ollama's format; error bubbles are left out.
    function history() {
      return messages.value
        .filter((m) => m.text && !m.error)
        .slice(-HISTORY_MESSAGES)
        .map((m) => ({ role: m.role === "user" ? "user" : "assistant", content: m.text }));
    }

    // ROLEPLAY ▶ Start: the partner's fixed first line is shown (and read aloud) without
    // asking the model; it goes to the model as history with the learner's first reply.
    function startRoleplay() {
      const sc = currentScenario.value;
      if (!sc || busy.value) return;
      newConversation();
      const msg = Vue.reactive({ role: "tutor", text: sc.opening, html: "" });
      messages.value.push(msg);
      addFurigana(msg);
      audioQueue.value.push({ text: sc.opening, language: "ja", sentence_id: 0 });
      processAudioQueue();
    }

    function newConversation() {
      messages.value = [];
      grammarSlug.value = null;
      audioQueue.value = [];
    }

    async function send(starter) {
      const text = (typeof starter === "string" ? starter : input.value).trim();
      if (!text || busy.value || tutorOff()) return;

      const past = history();
      input.value = "";
      messages.value.push({ role: "user", text });
      scrollBottom();

      // Add empty tutor bubble to stream into
      const idx = messages.value.length;
      messages.value.push({ role: "tutor", text: "", html: "" });
      const msg = messages.value[idx];
      scrollBottom();

      busy.value = true;
      closeES();
      audioQueue.value = []; // Clear audio queue for new response

      try {
        // POST to create SSE stream
        const res = await fetch("/api/tutor/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            message: text, mode: mode.value, history: past, grammar_slug: grammarSlug.value,
            scenario: mode.value === "ROLEPLAY" ? scenario.value : null,
            politeness: mode.value === "CORRECT" && politeness.value ? politeness.value : null,
          }),
        });

        if (!res.ok) {
          // The server explains what is wrong and how to fix it (see routers/tutor.py)
          const body = await res.json().catch(() => ({}));
          const detail = typeof body.detail === "string" ? body.detail : t("tutor.unavailable", { status: res.status });
          msg.text = "⚠️ " + detail;
          msg.error = true;
          if (res.status === 503) services.value = await fetchServiceStatus();
          busy.value = false;
          return;
        }

        // Read SSE stream from response body
        const reader = res.body.getReader();
        const dec = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += dec.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop();

          for (const line of lines) {
            if (line.startsWith("data: ")) {
              const chunk = line.slice(6);
              if (chunk === "[DONE]") continue;

              try {
                const item = JSON.parse(chunk);
                msg.text += item.token || "";   // shown as plain text while streaming
                if (item.token?.startsWith("[ERROR")) msg.error = true;

                // Read each finished, mostly-Japanese sentence aloud (the server splits them)
                if (item.sentence_complete && item.language === "ja" && item.sentence) {
                  audioQueue.value.push({ text: item.sentence, language: "ja", sentence_id: item.sentence_id });
                  processAudioQueue();
                }
                scrollBottom();
              } catch (e) {
                console.error("JSON parse error:", e, "chunk:", chunk);
              }
            }
          }
        }
        if (msg.text && !msg.error) await addFurigana(msg);
      } catch (e) {
        msg.text = "⚠️ " + t("tutor.stream_error", { error: e.message });
        msg.error = true;
      } finally {
        busy.value = false;
        scrollBottom();
      }
    }

    function onKeydown(e) {
      // While a Japanese IME is converting (e.g. たべる → 食べる), Enter confirms the
      // conversion; it must not send the half-typed message.
      if (e.isComposing || e.keyCode === 229) return;
      // In the email box Enter starts a new line; Ctrl+Enter (⌘+Enter) sends
      if (multiline.value ? e.key === "Enter" && (e.ctrlKey || e.metaKey) : e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        send();
      }
    }

    onMounted(async () => {
      // The health check can take a few seconds when Ollama is off; the rest need not wait for it
      fetchServiceStatus().then((s) => { services.value = s; });
      const [levelRes, scenarioRes] = await Promise.all([fetch("/api/tutor/level"), fetch("/api/tutor/scenarios")]);
      if (levelRes.ok) level.value = (await levelRes.json()).level;
      if (scenarioRes.ok) scenarios.value = await scenarioRes.json();

      // "Explain with tutor" from the grammar page: /tutor?mode=EXPLAIN&grammar=<slug>&pattern=<pattern>
      const q = route.query;
      if (q.mode && modes.includes(q.mode)) mode.value = q.mode;
      // A role-play from the Business page: /tutor?mode=ROLEPLAY&scenario=<id>
      scenario.value = scenarios.value.some((s) => s.id === q.scenario) ? q.scenario : scenarios.value[0]?.id ?? "";
      if (q.grammar) {
        grammarSlug.value = q.grammar;
        send(t("tutor.explain_msg", { pattern: q.pattern || t("tutor.this_point") }));
      }
    });

    onUnmounted(() => {
      closeES();
      if (animationFrameId) {
        cancelAnimationFrame(animationFrameId);
      }
      if (mediaRecorder && isRecording.value) {
        mediaRecorder.stop();
      }
    });

    return {
      modes,
      mode,
      messages,
      input,
      transcribedText,
      busy,
      isRecording,
      isTranscribing,
      chatEl,
      audioMuted,
      audioPlaying,
      send,
      newConversation,
      startRoleplay,
      level,
      grammarSlug,
      scenarios,
      scenario,
      currentScenario,
      politeness,
      multiline,
      STARTERS,
      onKeydown,
      startRecording,
      stopRecording,
      confirmTranscription,
      reRecord,
      processAudioQueue,
      services,
      tutorOff,
      speechOff,
      ttsOff,
    };
  },

  template: `
  <div style="max-width:760px; margin:0 auto">
    <div class="flex-row" style="justify-content:space-between">
      <h1 class="section-title">{{ t('tutor.title') }}</h1>
      <span class="muted" style="font-size:0.85rem">
        <span v-if="level">{{ t('tutor.level') }} <b>{{ level }}</b> ·</span>
        <router-link to="/settings">{{ t('tutor.change_level') }}</router-link>
        <button v-if="messages.length" class="btn-mini" style="margin-left:0.5rem" @click="newConversation" :disabled="busy">{{ t('tutor.new') }}</button>
      </span>
    </div>

    <service-notice :status="services" :show="['tutor', 'speech', 'tts']"></service-notice>

    <!-- Mode tabs -->
    <div class="mode-tabs">
      <button v-for="m in modes" :key="m"
              :class="['mode-tab', {active: mode === m}]"
              @click="mode = m" v-t="'mode.' + m"></button>
    </div>

    <!-- Business Japanese options -->
    <div v-if="mode === 'ROLEPLAY'" class="card mb-1" style="padding:0.75rem">
      <label class="flex-row" style="gap:0.5rem">
        <b v-t="'tutor.scenario'"></b>
        <select v-model="scenario" :disabled="busy" style="flex:1">
          <option v-for="s in scenarios" :key="s.id" :value="s.id">{{ s.title_ja }} ({{ s.title }})</option>
        </select>
      </label>
      <p v-if="currentScenario" class="muted mt-1" style="font-size:0.85rem">
        {{ t('tutor.scenario_help', { learner: currentScenario.learner, goal: currentScenario.goal }) }}
      </p>
    </div>
    <div v-if="mode === 'CORRECT'" class="flex-row mb-1" style="gap:0.5rem; font-size:0.9rem">
      <b v-t="'tutor.politeness'"></b>
      <select v-model="politeness" style="width:auto">
        <option value="">{{ t('tutor.pol_any') }}</option>
        <option value="casual">{{ t('tutor.pol_casual') }}</option>
        <option value="polite">{{ t('tutor.pol_polite') }}</option>
        <option value="business">{{ t('tutor.pol_business') }}</option>
      </select>
    </div>
    <p class="muted" style="font-size:0.8rem; margin-bottom:0.75rem">
      <template v-for="(m, i) in modes" :key="m"><template v-if="i"> &nbsp;|&nbsp; </template><b>{{ t('mode.' + m) }}</b> — {{ t('mode.' + m + '_help') }}</template>
    </p>

    <p class="muted" style="font-size:0.78rem; margin-bottom:0.75rem">
      {{ t('tutor.warning') }} <router-link to="/grammar">{{ t('tutor.grammar_cards') }} →</router-link>
      <br>{{ t('tutor.lookup_hint') }}
    </p>

    <!-- Chat window -->
    <div class="chat-window" ref="chatEl">
      <div v-if="messages.length === 0" class="muted" style="align-self:center; margin:auto">
        {{ t('tutor.empty') }}
      </div>
      <div v-for="(msg, i) in messages" :key="i" lang="ja" style="white-space:pre-wrap"
           :data-lookup="msg.role === 'tutor' ? 'tutor' : null"
           :class="['chat-bubble', msg.role === 'user' ? 'user' : 'tutor']">
        <template v-if="msg.role === 'tutor' && msg.html">
          <span v-html="msg.html"></span>
        </template>
        <template v-else>{{ msg.text }}</template>
        <span v-if="msg.role === 'tutor' && !msg.text && busy" style="opacity:0.6">▋</span>
      </div>
    </div>

    <!-- Transcription preview (if available) -->
    <div v-if="transcribedText" class="transcription-preview mt-1">
      <p class="muted" style="font-size:0.8rem; margin-bottom:0.3rem">{{ t('tutor.transcribed') }}</p>
      <div class="transcribed-text">{{ transcribedText }}</div>
      <div style="display:flex; gap:0.5rem; margin-top:0.5rem">
        <button @click="confirmTranscription" :disabled="tutorOff()" class="btn-good" style="flex:1">{{ t('tutor.send') }}</button>
        <button @click="reRecord" class="btn-warn" style="flex:1">{{ t('tutor.rerecord') }}</button>
      </div>
    </div>

    <!-- Input & Buttons -->
    <div style="display: flex; gap: 0.5rem; margin-top: 0.75rem">
      <!-- Microphone button -->
      <button
        @click="isRecording ? stopRecording() : startRecording()"
        :disabled="busy || isTranscribing || speechOff()"
        :class="['btn-icon', { recording: isRecording }]"
        :title="speechOff() ? t('tutor.voice_off') : t(isRecording ? 'tutor.stop_rec' : 'tutor.start_rec')"
      >
        {{ isRecording ? '🔴' : '🎤' }}
      </button>

      <!-- Audio controls -->
      <button
        @click="audioMuted = !audioMuted"
        :disabled="ttsOff()"
        :class="['btn-icon', { active: !audioMuted && !ttsOff() }]"
        :title="ttsOff() ? t('audio.off_note') : t('tutor.toggle_audio')"
      >
        {{ audioMuted || ttsOff() ? '🔇' : '🔊' }}
      </button>

      <!-- Text input (a larger box for emails) -->
      <textarea
        v-if="multiline"
        v-model="input"
        @keydown="onKeydown"
        rows="8"
        lang="ja"
        :placeholder="tutorOff() ? t('tutor.off') : t('tutor.paste_email')"
        :disabled="busy || isRecording || tutorOff()"
        style="flex: 1; resize: vertical"
      ></textarea>
      <input
        v-else
        v-model="input"
        @keydown="onKeydown"
        :placeholder="tutorOff() ? t('tutor.off') : t('tutor.type')"
        :disabled="busy || isRecording || tutorOff()"
        style="flex: 1"
      />

      <!-- Send button; with an empty box, TEACH / QUIZ / READ can start on their own -->
      <button v-if="mode === 'ROLEPLAY' && !messages.length" @click="startRoleplay()"
              :disabled="!currentScenario || tutorOff()" class="btn-good" :title="t('tutor.start_scene')">
        {{ t('tutor.start') }}
      </button>
      <button v-else-if="!input.trim() && STARTERS[mode] && !busy" @click="send(t(STARTERS[mode]))"
              :disabled="isRecording || tutorOff()" class="btn-good" :title="t(STARTERS[mode])">
        {{ t('tutor.start') }}
      </button>
      <button v-else @click="send()" :disabled="busy || !input.trim() || isRecording || tutorOff()" class="btn-good">
        {{ busy ? '…' : '送' }}
      </button>
    </div>

    <p class="muted mt-1" style="font-size:0.78rem">
      {{ t(multiline ? 'tutor.ctrl_enter' : 'tutor.enter') }} &nbsp;·&nbsp; {{ t('tutor.keys') }}
    </p>
  </div>
  `,
};
