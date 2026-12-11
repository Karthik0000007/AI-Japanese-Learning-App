/**
 * static/js/utils/lookup.js — "My deck": the lookup popup and saving sentences.
 *
 * Select Japanese text inside an element marked data-lookup="tutor" (or "example")
 * and a popup shows the dictionary words for it (GET /api/vocab/lookup), each with
 * 🔊 and "＋" (adds the word to My deck), and a button that saves the selection as
 * a sentence card (POST /api/sentences). <save-sentence> is the same for a whole
 * example sentence, with its English. Both are studied in the "mine" deck.
 */
const JAPANESE_TEXT = /[ぁ-ゖァ-ヺー一-鿿㐀-䶿々]/;

// A short message at the bottom of the screen ("Saved to My deck")
const mineNotice = Vue.reactive({ text: "", timer: null });

function showMineNotice(text) {
  clearTimeout(mineNotice.timer);
  mineNotice.text = text;
  mineNotice.timer = setTimeout(() => { mineNotice.text = ""; }, 5000);
}

// Save a sentence for the "mine" deck. Returns true when it is saved.
async function saveSentence(jp, en = "", source = "example") {
  try {
    const res = await fetch("/api/sentences", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jp, en, source }),
    });
    if (!res.ok) throw new Error(String(res.status));
    const saved = await res.json();
    // Saved, but not studied until My deck is one of the study decks
    showMineNotice(t(saved.deck_on ? "mine.saved" : "mine.saved_deck_off"));
    return true;
  } catch (err) {
    showMineNotice(t("common.not_saved"));
    return false;
  }
}

async function playJapanese(text) {
  const res = await fetch("/api/tts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  }).catch(() => null);
  if (!res || !res.ok) {
    showMineNotice(t("tts.unavailable"));
    return;
  }
  new Audio(URL.createObjectURL(await res.blob())).play().catch(() => {});
}

// <save-sentence :jp="ex.jp" :en="ex.en"></save-sentence>: "＋" that turns into "✓" once saved
const SaveSentence = {
  props: { jp: String, en: { type: String, default: "" }, source: { type: String, default: "example" } },
  setup(props) {
    const saved = Vue.ref(false);
    async function save() {
      if (!saved.value) saved.value = await saveSentence(props.jp, props.en, props.source);
    }
    return { saved, save };
  },
  template: `
    <button class="btn-mini" @click.stop="save" :title="t(saved ? 'mine.in_deck' : 'mine.save_sentence')">
      {{ saved ? '✓' : '＋' }}
    </button>`,
};

// The selected text, without the furigana (<rt>) that sit inside it
function selectedJapanese(selection) {
  const fragment = selection.getRangeAt(0).cloneContents();
  fragment.querySelectorAll("rt, rp").forEach((n) => n.remove());
  return fragment.textContent.replace(/\s+/g, " ").trim();
}

const LookupPopup = {
  setup() {
    const { reactive, onMounted, onUnmounted } = Vue;
    const popup = reactive({ open: false, text: "", source: "tutor", x: 0, y: 0, hits: [], loading: false, saved: false });
    let request = 0;   // a newer selection wins over an older, slower lookup

    async function onSelectionEnd(e) {
      if (e.target.closest?.(".lookup-popup")) return;
      if (e.type === "keyup" && !e.shiftKey && e.key !== "Shift") return;   // only Shift + arrows selects
      const selection = window.getSelection();
      if (!selection || selection.isCollapsed || !selection.rangeCount) return;
      const node = selection.anchorNode;
      const zone = (node.nodeType === 1 ? node : node.parentElement)?.closest("[data-lookup]");
      const text = zone ? selectedJapanese(selection) : "";
      if (!text || text.length > 200 || !JAPANESE_TEXT.test(text)) return;

      const box = selection.getRangeAt(0).getBoundingClientRect();
      Object.assign(popup, {
        open: true, text, source: zone.dataset.lookup || "lookup", saved: false, hits: [], loading: true,
        x: Math.max(8, Math.min(box.left + window.scrollX, window.scrollX + window.innerWidth - 340)),
        y: box.bottom + window.scrollY + 8,
      });
      const mine = ++request;
      const res = await fetch(`/api/vocab/lookup?q=${encodeURIComponent(text)}`).catch(() => null);
      if (mine !== request) return;
      popup.hits = res && res.ok ? await res.json() : [];
      popup.loading = false;
    }

    function close() { popup.open = false; }
    function onMouseDown(e) { if (popup.open && !e.target.closest?.(".lookup-popup")) close(); }
    function onKey(e) {
      if (e.key !== "Escape" || !popup.open) return;
      window.getSelection()?.removeAllRanges();
      close();
    }

    async function saveSelection() {
      popup.saved = await saveSentence(popup.text, "", popup.source === "example" ? "example" : "lookup");
    }

    async function addWord(hit) {
      const res = await fetch(`/api/vocab/${hit.id}/mine`, { method: "POST" });
      if (res.ok) {
        hit.tags = (await res.json()).tags;
        showMineNotice(t("mine.word_added", { word: hit.word }));
      }
    }

    const inMine = (hit) => (hit.tags || []).includes("mine");
    const levelClass = (level) => (level ? `pill pill-${level}` : "");

    onMounted(() => {
      document.addEventListener("mouseup", onSelectionEnd);
      document.addEventListener("keyup", onSelectionEnd);    // selecting with Shift + arrows
      document.addEventListener("mousedown", onMouseDown);
      document.addEventListener("keydown", onKey);
    });
    onUnmounted(() => {
      document.removeEventListener("mouseup", onSelectionEnd);
      document.removeEventListener("keyup", onSelectionEnd);
      document.removeEventListener("mousedown", onMouseDown);
      document.removeEventListener("keydown", onKey);
    });

    return { popup, mineNotice, close, saveSelection, addWord, inMine, levelClass, playJapanese };
  },
  template: `
    <div v-if="popup.open" class="lookup-popup card" :style="{ left: popup.x + 'px', top: popup.y + 'px' }"
         role="dialog" :aria-label="t('mine.lookup')">
      <div class="flex-row" style="justify-content:space-between; gap:0.5rem">
        <span lang="ja" class="lookup-text">{{ popup.text }}</span>
        <button class="btn-mini" @click="close" :title="t('common.close')">✕</button>
      </div>
      <button class="btn-secondary lookup-save" @click="saveSelection" :disabled="popup.saved">
        {{ t(popup.saved ? 'mine.in_deck' : 'mine.save_sentence') }}
      </button>
      <div v-if="popup.loading" class="muted mt-1">{{ t('mine.looking_up') }}</div>
      <div v-else-if="!popup.hits.length" class="muted mt-1">{{ t('mine.no_words') }}</div>
      <div v-for="hit in popup.hits" :key="hit.id" class="lookup-hit">
        <div class="flex-row" style="gap:0.4rem; flex-wrap:wrap">
          <b lang="ja">{{ hit.word }}</b>
          <span lang="ja" class="muted" v-if="hit.reading !== hit.word">【{{ hit.reading }}】</span>
          <span :class="levelClass(hit.jlpt_level)">{{ hit.jlpt_level }}</span>
          <span style="flex:1"></span>
          <button class="btn-mini" @click="playJapanese(hit.reading)" :title="t('audio.listen')">🔊</button>
          <button class="btn-mini" @click="addWord(hit)" :disabled="inMine(hit)"
                  :title="t(inMine(hit) ? 'mine.in_deck' : 'mine.add_word')">{{ inMine(hit) ? '✓' : '＋' }}</button>
        </div>
        <div class="muted lookup-meaning">{{ hit.meaning }}</div>
      </div>
    </div>
    <div v-if="mineNotice.text" class="mine-notice" role="status">
      {{ mineNotice.text }} <router-link to="/mine" v-t="'mine.open'"></router-link>
    </div>`,
};
