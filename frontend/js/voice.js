/**
 * QueryMind AI — Voice-to-SQL & Multi-Turn Conversation Client Module
 * Features 5 (Multi-Turn Chat) & 6 (Voice-to-SQL).
 */

function voiceEscapeHtml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ── Voice Input (Web Speech API) ─────────────────────────────────────────────

const voiceInput = {
  recognition: null,
  isListening: false,

  init() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const btn = document.getElementById("voiceMicBtn");
    if (!SpeechRecognition) {
      if (btn) btn.style.display = "none";
      return;
    }

    try {
      this.recognition = new SpeechRecognition();
      this.recognition.lang = "en-US";
      this.recognition.continuous = false;
      this.recognition.interimResults = true;

      this.recognition.onstart = () => {
        this.isListening = true;
        this._updateUI(true);
        showToast("🎙️ Listening… speak your business question clearly!", "info");
      };

      this.recognition.onresult = (event) => {
        const transcript = Array.from(event.results)
          .map(r => r[0].transcript)
          .join("");

        const input = document.getElementById("queryInput");
        if (input) {
          input.value = transcript;
          input.dispatchEvent(new Event("input"));
        }

        if (event.results[0].isFinal) {
          this._updateUI(false);
          this.isListening = false;
          showToast("🎙️ Speech captured! Click 'Ask AI' to run.", "success");
        }
      };

      this.recognition.onerror = (event) => {
        this._updateUI(false);
        this.isListening = false;
        if (event.error === "not-allowed") {
          showToast("Microphone access was denied. Allow mic permissions in your browser.", "error");
        } else if (event.error !== "no-speech") {
          showToast(`Voice recognition error: ${event.error}`, "error");
        }
      };

      this.recognition.onend = () => {
        this._updateUI(false);
        this.isListening = false;
      };
    } catch (e) {
      if (btn) btn.style.display = "none";
    }
  },

  toggle() {
    if (!this.recognition) {
      showToast("Voice-to-SQL is not supported in this browser. Please use Chrome or Edge.", "error");
      return;
    }

    if (this.isListening) {
      this.recognition.stop();
    } else {
      try {
        this.recognition.start();
      } catch (e) {
        showToast("Could not start voice recognition.", "error");
      }
    }
  },

  _updateUI(listening) {
    const btn = document.getElementById("voiceMicBtn");
    if (!btn) return;
    if (listening) {
      btn.classList.add("listening");
      btn.textContent = "🔴";
      btn.title = "Listening… Click to stop";
    } else {
      btn.classList.remove("listening");
      btn.textContent = "🎙️";
      btn.title = "Voice-to-SQL: Click and speak your question";
    }
  },
};

// ── Multi-Turn Conversation Session (Feature 5) ─────────────────────────────

const chatSession = {
  token: null,
  history: [],

  async init() {
    const saved = localStorage.getItem("querymind_session_token");
    if (saved) {
      this.token = saved;
      await this.loadHistory();
    } else {
      await this.start();
    }
  },

  async start() {
    try {
      const authToken = localStorage.getItem("querymind_token");
      const resp = await fetch("/api/conversations/start", {
        method: "POST",
        headers: authToken ? { "Authorization": `Bearer ${authToken}` } : {},
      });
      if (resp.ok) {
        const data = await resp.json();
        this.token = data.session_token;
        this.history = [];
        localStorage.setItem("querymind_session_token", this.token);
        this.render();
      }
    } catch {
      // Offline or network error - query still works without multi-turn
    }
  },

  async loadHistory() {
    if (!this.token) return;
    try {
      const resp = await fetch(`/api/conversations/${this.token}/history`);
      if (resp.ok) {
        const data = await resp.json();
        this.history = data.turns || [];
        this.render();
      } else if (resp.status === 404) {
        // Session expired, start fresh
        await this.start();
      }
    } catch {
      // Ignore
    }
  },

  addTurn(question, result) {
    this.history.push({
      id: result.id,
      question: question,
      sql: result.sql,
      explanation: result.ai_explanation,
      status: result.status,
      created_at: new Date().toLocaleTimeString(),
    });
    this.render();
  },

  async newSession() {
    this.history = [];
    this.token = null;
    localStorage.removeItem("querymind_session_token");
    await this.start();
    showToast("🔄 New conversation thread started! Context reset.", "info");
  },

  render() {
    const card = document.getElementById("chatThreadCard");
    const list = document.getElementById("chatHistoryList");
    const badge = document.getElementById("chatTurnsCount");
    if (!card || !list) return;

    if (!this.history.length) {
      card.style.display = "none";
      return;
    }

    card.style.display = "block";
    if (badge) badge.textContent = `${this.history.length} turn${this.history.length > 1 ? "s" : ""}`;

    list.innerHTML = this.history.map((turn, idx) => `
      <div class="chat-turn-item">
        <div class="chat-turn-user">
          <span class="chat-turn-num">${idx + 1}</span>
          <span class="chat-turn-q">${voiceEscapeHtml(turn.question)}</span>
        </div>
        <div class="chat-turn-ai">
          <span class="chat-turn-ai-icon">💡</span>
          <span class="chat-turn-ai-text">${voiceEscapeHtml((turn.explanation || turn.sql || "Query completed").slice(0, 180))}…</span>
        </div>
      </div>
    `).join("");

    list.scrollTop = list.scrollHeight;
  },
};

window.voiceInput = voiceInput;
window.chatSession = chatSession;

// Wire up
document.addEventListener("DOMContentLoaded", () => {
  voiceInput.init();
  chatSession.init();
});
