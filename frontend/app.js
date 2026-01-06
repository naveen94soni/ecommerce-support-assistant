const API_BASE = "http://localhost:8000";

const chatWindow = document.getElementById("chat-window");
const chatForm = document.getElementById("chat-form");
const userInput = document.getElementById("user-input");
const sendBtn = document.getElementById("send-btn");
const statusEl = document.getElementById("status");
const convIdEl = document.getElementById("conversation-id");

let conversationId = `conv-${Date.now()}`;

convIdEl.textContent = conversationId;

function appendMessage(role, text, meta) {
  const wrapper = document.createElement("div");
  wrapper.classList.add("message", role);

  wrapper.textContent = text;

  if (meta) {
    const metaDiv = document.createElement("div");
    metaDiv.classList.add("meta-line");
    metaDiv.textContent = meta;
    wrapper.appendChild(document.createElement("br"));
    wrapper.appendChild(metaDiv);
  }

  chatWindow.appendChild(wrapper);
  chatWindow.scrollTop = chatWindow.scrollHeight;
}

function setStatus(text, kind = "") {
  statusEl.textContent = text;
  statusEl.className = "status";
  if (kind) statusEl.classList.add(kind);
}

async function sendMessage(message) {
  setStatus("Sending...", "");
  sendBtn.disabled = true;
  userInput.disabled = true;

  appendMessage("user", message);

  try {
    const resp = await fetch(`${API_BASE}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        conversation_id: conversationId
      })
    });

    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }

    const data = await resp.json();

    conversationId = data.conversation_id || conversationId;
    convIdEl.textContent = conversationId;

    const metaParts = [];
    metaParts.push(`Intent: ${data.intent} (${Math.round(data.confidence * 100)}%)`);
    if (data.tools_used?.length) {
      metaParts.push(`Tools: ${data.tools_used.join(", ")}`);
    }
    if (data.sources?.length) {
      metaParts.push(`Sources: ${data.sources.join(", ")}`);
    }
    if (data.escalated) {
      metaParts.push(`Escalated: ${data.escalation_reason || "Yes"}`);
    }

    appendMessage("assistant", data.response, metaParts.join(" • "));
    setStatus("Ready", "ok");
  } catch (err) {
    console.error(err);
    appendMessage("system", "Error contacting backend. Check console.", null);
    setStatus("Request failed", "error");
  } finally {
    sendBtn.disabled = false;
    userInput.disabled = false;
    userInput.focus();
  }
}

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = userInput.value.trim();
  if (!text) return;
  userInput.value = "";
  sendMessage(text);
});

setStatus("Ready", "ok");
userInput.focus();
