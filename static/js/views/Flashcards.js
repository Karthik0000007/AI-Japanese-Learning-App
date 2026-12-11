/**
 * static/js/views/Flashcards.js - SRS review session.
 *
 * The question side shows the word or kanji only (the reading is what you are
 * testing); "Reveal" shows the reading, meaning and an example sentence.
 * Three answer modes (Settings → answer_mode):
 *   flip:   think of the reading, reveal, grade yourself;
 *   type:   type the reading (kana with an IME, or romaji); the server checks it
 *           and preselects a grade, which you can still change;
 *   listen: hear the example sentence (or the word) and type the missing word.
 *           Kanji cards stay typing cards; without Japanese audio every card does.
 * Grammar cards show an example sentence with the grammar blanked out; the
 * answer is the missing part (the sentence changes with each successful review).
 * Sentence cards (saved to My deck, utils/lookup.js) are always flip cards:
 * read the sentence, then check its furigana, meaning and audio.
 * Keys: Space/Enter = reveal, 1-4 = Again/Hard/Good/Easy.
 */
// label and hint are i18n keys (grade.again, grade.again_hint, ...)
const GRADES = [
  { score: 0, key: "1", label: "grade.again", hint: "grade.again_hint", cls: "btn-again" },
  { score: 3, key: "2", label: "grade.hard", hint: "grade.hard_hint", cls: "btn-hard" },
  { score: 4, key: "3", label: "grade.good", hint: "grade.good_hint", cls: "btn-good" },
  { score: 5, key: "4", label: "grade.easy", hint: "grade.easy_hint", cls: "btn-easy" },
];

// Example sentences carry furigana as <ruby> markup built by the server; keep only that.
function safeRuby(html) {
  return DOMPurify.sanitize(html || "", { ALLOWED_TAGS: ["ruby", "rt", "rp", "mark"], ALLOWED_ATTR: [] });
}

const FlashcardsView = {
  name: "Flashcards",
  setup() {
    const { ref, computed, onMounted, onUnmounted, nextTick } = Vue;

    const queue = ref([]);
    const idx = ref(0);
    const revealed = ref(false);
    const sessionId = ref(null);
    const loading = ref(true);
    const loadError = ref("");
    const done = ref(false);
    const stats = ref({ correct: 0, incorrect: 0 });
    const settings = ref({ card_front: "kanji", answer_mode: "flip", furigana: "always" });
    const typed = ref("");
    const check = ref(null);          // {correct, accepted, suggested_grade} in typing mode
    const answerInput = ref(null);
    const audio = ref(null);
    const ttsError = ref("");
    const services = ref(null);  // utils/health.js; null until /api/health answers
    const ttsOff = () => services.value?.tts === false;
    const relearned = new Set();      // cards already shown again after "Again" this session

    const card = computed(() => queue.value[idx.value] ?? null);
    // Listening needs Japanese audio; until /api/health answers, assume it is there.
    const listenMode = computed(() => settings.value.answer_mode === "listen" && !ttsOff());
    const listenFallback = computed(() => settings.value.answer_mode === "listen" && ttsOff());
    const typingMode = computed(() =>
      ["type", "listen"].includes(settings.value.answer_mode) && !isSentence(card.value));

    async function startSession() {
      loading.value = true;
      loadError.value = "";
      try {
        const settingsRes = await fetch("/api/settings");
        if (settingsRes.ok) settings.value = { ...settings.value, ...(await settingsRes.json()) };

        // Due reviews first (every level), then today's new cards from the study decks.
        const [dueRes, newRes, sessRes] = await Promise.all([
          fetch("/api/cards/due"),
          fetch("/api/cards/new", { method: "POST" }),  // introduces today's new cards
          fetch("/api/cards/sessions", { method: "POST" }),
        ]);
        if (!dueRes.ok || !newRes.ok || !sessRes.ok) throw new Error("server error");
        const dueCards = await dueRes.json();
        const newCards = await newRes.json();
        sessionId.value = (await sessRes.json()).session_id;
        queue.value = [...dueCards, ...newCards];
        done.value = queue.value.length === 0;
      } catch (err) {
        loadError.value = t("fc.load_error");
      } finally {
        loading.value = false;
        focusAnswer();
        autoPlay();
      }
    }

    // In listening mode each new card plays its sentence once by itself.
    function autoPlay() {
      if (card.value && listening(card.value)) speak(listenText(card.value));
    }

    function focusAnswer() {
      if (typingMode.value) nextTick(() => answerInput.value?.focus());
    }

    async function submitTyped() {
      if (!card.value || revealed.value || !typed.value.trim()) return;
      const res = await fetch(`/api/cards/${card.value.card_id}/check`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answer: typed.value }),
      });
      if (res.ok) check.value = await res.json();
      revealed.value = true;
    }

    function onAnswerKeydown(e) {
      // While a Japanese IME is converting, Enter confirms the conversion: don't submit.
      if (e.isComposing || e.keyCode === 229) return;
      if (e.key === "Enter") {
        e.preventDefault();
        submitTyped();
      }
    }

    function reveal() {
      if (!card.value) return;
      if (typingMode.value && !revealed.value && typed.value.trim()) {
        submitTyped();
        return;
      }
      revealed.value = true;
    }

    async function grade(score) {
      if (!card.value || !revealed.value) return;

      const c = card.value;
      const reviewUrl = sessionId.value
        ? `/api/cards/review?session_id=${encodeURIComponent(sessionId.value)}`
        : "/api/cards/review";

      await fetch(reviewUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ card_id: c.card_id, grade: score }),
      });

      if (score >= 3) stats.value.correct++;
      else stats.value.incorrect++;

      // A forgotten card comes back once at the end of the session, like a learning step.
      if (score === 0 && !relearned.has(c.card_id)) {
        relearned.add(c.card_id);
        queue.value.push(c);
      }

      idx.value++;
      revealed.value = false;
      typed.value = "";
      check.value = null;
      ttsError.value = "";

      if (idx.value >= queue.value.length) {
        done.value = true;
        if (sessionId.value) {
          await fetch(`/api/cards/sessions/${sessionId.value}`, { method: "PATCH" });
        }
      } else {
        focusAnswer();
        autoPlay();
      }
    }

    function onKeydown(e) {
      if (!card.value || done.value || e.target.tagName === "INPUT") return;
      if (!revealed.value && (e.key === " " || e.key === "Enter")) {
        e.preventDefault();
        reveal();
        return;
      }
      const g = GRADES.find((x) => x.key === e.key);
      if (revealed.value && g) grade(g.score);
    }

    async function speak(text, speed = 1.0) {
      if (!text || ttsOff()) return;
      ttsError.value = "";
      try {
        const res = await fetch("/api/tts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, speed }),
        });
        if (!res.ok) {
          ttsError.value = t("tts.failed", { status: res.status });
          return;
        }
        const blob = await res.blob();
        if (!blob || blob.size === 0) {
          ttsError.value = t("tts.empty");
          return;
        }
        if (audio.value) {
          audio.value.pause();
          URL.revokeObjectURL(audio.value.src);
        }
        audio.value = new Audio(URL.createObjectURL(blob));
        audio.value.onerror = () => { ttsError.value = t("tts.playback"); };
        audio.value.play().catch(() => { ttsError.value = t("tts.autoplay"); });
      } catch (err) {
        ttsError.value = t("tts.unavailable");
      }
    }

    // ── What the card shows ──────────────────────────────────────────────────
    const isKanji = (c) => c?.item_type === "kanji";
    const isGrammar = (c) => c?.item_type === "grammar";
    const isSentence = (c) => c?.item_type === "sentence";
    const sentenceBack = (c) => (furiganaOn() ? safeRuby(c.ruby) : safeRuby(c.jp));
    const front = (c) => (isKanji(c) ? c.character : c?.word) || "?";
    const isKanaOnly = (c) => c?.item_type === "vocab" && c?.word === c?.reading;
    const kindLabel = (c) => {
      if (isGrammar(c) && c.category !== "jlpt") return t(c.category === "keigo" ? "kind.keigo" : "kind.business");
      return c?.item_type ? t("kind." + c.item_type) : "";
    };
    const furiganaOn = () => settings.value.furigana !== "off";
    // Grammar sentence: with furigana (ruby) or plain, blanked (front) or with the answer marked (back)
    const grammarFront = (c) => (furiganaOn() ? safeRuby(c.example.cloze_ruby) : safeRuby(c.example.cloze));
    const grammarBack = (c) =>
      furiganaOn() ? safeRuby(c.example.answer_ruby)
                   : safeRuby(c.example.jp.replace(c.example.answer, `<mark>${c.example.answer}</mark>`));
    const showReadingOnFront = (c) =>
      !isKanji(c) && !isKanaOnly(c) && settings.value.card_front === "kanji+reading";
    const meaning = (c) => (Array.isArray(c?.meaning) ? c.meaning.join(", ") : c?.meaning || "");
    const joinReadings = (list) => (list && list.length ? list.join("、") : "—");
    const levelClass = (level) => (level ? `pill pill-${level}` : "");
    const exampleHtml = (c) =>
      settings.value.furigana === "off" || !c?.example_ruby ? null : safeRuby(c.example_ruby);
    const speakText = (c) => {
      if (isGrammar(c)) return c.example.jp;
      if (isSentence(c)) return c.jp;
      return typeof getTtsTextForCard === "function" ? getTtsTextForCard(c) : (c?.reading || front(c));
    };
    const suggested = (score) => check.value && check.value.suggested_grade === score;
    // Listening drill: what is played, and the blanked sentence shown with it
    const listening = (c) => listenMode.value && !isKanji(c) && !isSentence(c);
    const listenText = (c) => {
      if (isGrammar(c)) return c.example.jp;
      return c.example_cloze ? c.example_jp : c.reading;   // the kana reading is never misread
    };
    const vocabCloze = (c) => (furiganaOn() ? safeRuby(c.example_cloze_ruby) : safeRuby(c.example_cloze));
    // Before the reveal, Listen replays the drill audio; afterwards it reads the card
    const playText = (c) => (listening(c) && !revealed.value ? listenText(c) : speakText(c));
    const placeholder = (c) => {
      if (listening(c)) return t(isGrammar(c) || c.example_cloze ? "fc.ph_listen_part" : "fc.ph_listen_word");
      if (isGrammar(c)) return t("fc.ph_grammar");
      return t(isKanji(c) ? "fc.ph_kanji" : "fc.ph_reading");
    };

    onMounted(async () => {
      window.addEventListener("keydown", onKeydown);
      fetchServiceStatus().then((s) => { services.value = s; });
      await startSession();
    });
    onUnmounted(async () => {
      window.removeEventListener("keydown", onKeydown);
      if (sessionId.value && !done.value) {
        await fetch(`/api/cards/sessions/${sessionId.value}`, { method: "PATCH" });
      }
      if (audio.value) {
        audio.value.pause();
        URL.revokeObjectURL(audio.value.src);
      }
    });

    return {
      GRADES, queue, idx, card, revealed, loading, loadError, done, stats, settings,
      typingMode, typed, check, answerInput, ttsError, services, ttsOff,
      listenFallback, listening, vocabCloze, playText, placeholder,
      reveal, grade, speak, onAnswerKeydown, submitTyped,
      isKanji, isGrammar, isSentence, sentenceBack, kindLabel, grammarFront, grammarBack,
      front, isKanaOnly, showReadingOnFront, meaning, joinReadings, levelClass,
      exampleHtml, speakText, suggested,
    };
  },

  template: `
  <div style="max-width:640px; margin:0 auto">
    <div class="flex-row" style="justify-content:space-between">
      <h1 class="section-title">{{ t('fc.title') }}</h1>
      <router-link to="/settings" class="muted" style="font-size:0.85rem">{{ t('fc.settings') }}</router-link>
    </div>
    <service-notice :status="services" :show="['tts']"></service-notice>
    <p v-if="listenFallback" class="muted mt-1">{{ t('fc.listen_fallback') }}</p>

    <div v-if="loading" class="muted">{{ t('fc.loading') }}</div>
    <div v-else-if="loadError" class="card mt-2" style="color:var(--err)">{{ loadError }}</div>

    <div v-else-if="done" class="card mt-2" style="text-align:center">
      <div style="font-size:3rem">🎉</div>
      <h2>{{ t(stats.correct + stats.incorrect ? 'fc.complete' : 'fc.nothing') }}</h2>
      <p class="muted mt-1" v-if="stats.correct + stats.incorrect">
        {{ t('fc.result', { correct: stats.correct, incorrect: stats.incorrect }) }}
      </p>
      <p class="muted mt-1" v-else>
        {{ t('fc.nothing_help') }}
        <router-link to="/settings">{{ t('nav.settings') }}</router-link>
      </p>
      <div class="flex-row mt-2" style="justify-content:center; gap:1rem">
        <button class="btn-good" @click="$router.push('/')">{{ t('fc.back') }}</button>
      </div>
    </div>

    <template v-else-if="card">
      <div class="flex-row muted" style="justify-content:space-between; font-size:0.85rem">
        <span>
          <span :class="levelClass(card.jlpt_level)">{{ card.jlpt_level }}</span>
          <span v-if="(card.tags || []).includes('business')" class="pill pill-biz" lang="ja">ビジネス</span>
          &nbsp;{{ kindLabel(card) }}<span v-if="card.reps === 0">{{ t('fc.new') }}</span>
        </span>
        <span>{{ t('fc.card_of', { n: idx + 1, total: queue.length }) }}</span>
      </div>

      <div class="study-card mt-1">
        <!-- Question -->
        <div class="study-front" v-if="isGrammar(card)" @click="!typingMode && reveal()">
          <!-- Keigo cards say which form is wanted (言う・尊敬語) -->
          <div v-if="card.example.hint" class="pill pill-biz mb-1" lang="ja">{{ card.example.hint }}</div>
          <div class="grammar-cloze" lang="ja" v-html="grammarFront(card)"></div>
          <div class="muted mt-1">{{ card.example.en }}</div>
          <p class="muted mt-1" style="font-size:0.8rem" v-if="!revealed && !typingMode">
            {{ t('fc.ask_grammar') }} &nbsp;·&nbsp; {{ t('fc.space') }}
          </p>
          <p class="muted mt-1" style="font-size:0.8rem" v-if="!revealed && listening(card)">
            {{ t('fc.listen_part') }}
          </p>
        </div>
        <div class="study-front" v-else-if="isSentence(card)" @click="reveal()">
          <div class="grammar-cloze" lang="ja">{{ card.jp }}</div>
          <p class="muted mt-1" style="font-size:0.8rem" v-if="!revealed">
            {{ t('fc.ask_sentence') }} &nbsp;·&nbsp; {{ t('fc.space') }}
          </p>
        </div>
        <div class="study-front" v-else-if="listening(card)">
          <div v-if="card.example_cloze" class="grammar-cloze" lang="ja" v-html="vocabCloze(card)"></div>
          <div v-else class="fc-word" aria-hidden="true">🎧</div>
          <p class="muted mt-1" style="font-size:0.8rem" v-if="!revealed">
            {{ t(card.example_cloze ? 'fc.listen_word_blank' : 'fc.listen_word') }}
          </p>
        </div>
        <div class="study-front" v-else @click="!typingMode && reveal()">
          <div class="fc-word" lang="ja">{{ front(card) }}</div>
          <div class="fc-reading" lang="ja" v-if="showReadingOnFront(card)">{{ card.reading }}</div>
          <p class="muted mt-1" style="font-size:0.8rem" v-if="!revealed && !typingMode">
            {{ t(isKanji(card) ? 'fc.ask_kanji' : (isKanaOnly(card) ? 'fc.ask_meaning' : 'fc.ask_word')) }}
            &nbsp;·&nbsp; {{ t('fc.space') }}
          </p>
        </div>

        <!-- Typing mode: answer box -->
        <div v-if="typingMode" class="study-type">
          <input ref="answerInput" v-model="typed" lang="ja" :disabled="revealed"
                 @keydown="onAnswerKeydown" autocomplete="off" autocapitalize="off" spellcheck="false"
                 :placeholder="placeholder(card)" />
          <div v-if="check" :class="['type-result', check.correct ? 'ok' : 'err']">
            {{ t(check.correct ? 'fc.correct' : 'fc.not_quite') }}
            <span v-if="!check.correct" lang="ja"> — {{ check.accepted.slice(0, 4).join('、') }}</span>
          </div>
        </div>

        <!-- Answer -->
        <div v-if="revealed" class="study-back" data-lookup="example">
          <template v-if="isSentence(card)">
            <div class="grammar-cloze" lang="ja">
              <span v-html="sentenceBack(card)"></span>
              <button class="btn-mini" @click.stop="speak(card.jp)" :disabled="ttsOff()" :title="t('fc.listen_sentence')">🔊</button>
            </div>
            <div class="fc-meaning" v-if="card.meaning">{{ card.meaning }}</div>
            <p class="muted mt-1" style="font-size:0.85rem" v-else>{{ t('fc.sentence_no_meaning') }}</p>
          </template>
          <template v-else-if="isGrammar(card)">
            <div class="grammar-cloze" lang="ja">
              <span v-html="grammarBack(card)"></span>
              <button class="btn-mini" @click.stop="speak(card.example.jp)" :disabled="ttsOff()" :title="t('fc.listen_sentence')">🔊</button>
              <save-sentence :jp="card.example.jp" :en="card.example.en"></save-sentence>
            </div>
            <div class="grammar-pattern mt-1" lang="ja">{{ card.pattern }}</div>
            <div class="fc-meaning">{{ card.meaning }}</div>
            <div class="grammar-notes mt-1">
              <div><span class="muted" v-t="'grammar.form'"></span> <span lang="ja">{{ card.formation }}</span></div>
              <div><span class="muted" v-t="'grammar.note'"></span> {{ card.nuance }}</div>
            </div>
          </template>
          <template v-else-if="!isKanji(card)">
            <div class="fc-word" lang="ja" v-if="listening(card)">{{ card.word }}</div>
            <div class="fc-reading" lang="ja" v-if="!isKanaOnly(card)">{{ card.reading }}</div>
            <div class="fc-meaning">{{ meaning(card) || t('fc.no_meaning') }}</div>
            <div class="muted" style="font-size:0.8rem" v-if="card.part_of_speech">{{ card.part_of_speech }}</div>
            <div v-if="card.example_jp" class="example mt-1">
              <div class="example-jp" lang="ja">
                <span v-if="exampleHtml(card)" v-html="exampleHtml(card)"></span>
                <span v-else>{{ card.example_jp }}</span>
                <button class="btn-mini" @click.stop="speak(card.example_jp)" :disabled="ttsOff()" :title="t('fc.listen_sentence')">🔊</button>
                <save-sentence :jp="card.example_jp" :en="card.example_en || ''"></save-sentence>
              </div>
              <div class="example-en muted">{{ card.example_en }}</div>
            </div>
          </template>
          <template v-else>
            <div class="fc-meaning">{{ meaning(card) || t('fc.no_meaning') }}</div>
            <div class="kanji-readings mt-1" lang="ja">
              <div><span class="muted" v-t="'fc.on'"></span> {{ joinReadings(card.on_yomi) }}</div>
              <div><span class="muted" v-t="'fc.kun'"></span> {{ joinReadings(card.kun_yomi) }}</div>
            </div>
            <div class="muted mt-1" v-if="card.example_word">{{ t('kanji.example') }} <span lang="ja">{{ card.example_word }}</span></div>
          </template>
        </div>
      </div>

      <div style="text-align:center; margin-top:0.75rem; display:flex; gap:0.5rem; justify-content:center; flex-wrap:wrap">
        <button v-if="!revealed" @click="reveal" class="btn-secondary">
          {{ t(typingMode ? 'fc.check' : 'fc.reveal') }}
        </button>
        <!-- A grammar sentence read aloud would give away the blank, so outside the
             listening drill it waits for the reveal -->
        <button v-if="revealed || card.item_type !== 'grammar' || listening(card)" @click="speak(playText(card))"
                :disabled="ttsOff()" class="btn-secondary"
                :title="ttsOff() ? t('audio.off_note') : t('audio.listen')">
          🔊 {{ t(listening(card) && !revealed ? 'fc.play_again' : 'audio.listen') }}
        </button>
        <button v-if="listening(card) && !revealed" @click="speak(playText(card), 0.8)" class="btn-secondary"
                :title="t('fc.slower_title')">
          {{ t('fc.slower') }}
        </button>
      </div>
      <p v-if="ttsError" class="muted mt-1" style="text-align:center; color: var(--warn)">{{ ttsError }}</p>

      <div class="grade-buttons mt-2" v-if="revealed">
        <button v-for="g in GRADES" :key="g.score" :class="[g.cls, { suggested: suggested(g.score) }]" @click="grade(g.score)">
          {{ t(g.label) }}<br><small>{{ t(g.hint) }} · {{ g.key }}</small>
        </button>
      </div>
    </template>
  </div>
  `,
};
