const $ = (selector) => document.querySelector(selector);
const state = { token: sessionStorage.getItem("si-token") || "", conversationId: null };

function headers() {
  const base = { "Content-Type": "application/json" };
  if (state.token) base.Authorization = `Bearer ${state.token}`;
  return base;
}

async function api(path, options = {}) {
  const response = await fetch(path, { ...options, headers: { ...headers(), ...(options.headers || {}) } });
  const type = response.headers.get("Content-Type") || "";
  const payload = type.includes("json") ? await response.json() : await response.text();
  if (!response.ok) {
    const message = payload && payload.error ? payload.error : `HTTP ${response.status}`;
    throw new Error(message);
  }
  return payload;
}

function setStatus(text, kind) {
  const pill = $("#status");
  pill.textContent = text;
  pill.className = `pill ${kind || ""}`;
}

function addBubble(role, content, meta) {
  const node = document.createElement("div");
  node.className = `bubble ${role}`;
  node.textContent = content;
  if (meta) {
    const foot = document.createElement("span");
    foot.className = "meta";
    foot.textContent = meta;
    node.appendChild(foot);
  }
  $("#messages").appendChild(node);
  $("#messages").scrollTop = $("#messages").scrollHeight;
}

async function refreshConversations() {
  const data = await api("/api/conversations");
  const list = $("#conversations");
  list.replaceChildren();
  for (const item of data.conversations) {
    const row = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = item.title || "محادثة";
    button.className = item.id === state.conversationId ? "active" : "";
    button.addEventListener("click", () => openConversation(item));
    row.appendChild(button);
    list.appendChild(row);
  }
}

function renderMessages(messages) {
  const box = $("#messages");
  box.replaceChildren();
  for (const item of messages) {
    addBubble(item.role, item.content, item.provider ? `المزوّد: ${item.provider}` : "");
  }
}

async function openConversation(item) {
  state.conversationId = item.id;
  $("#chat-title").textContent = item.title || "محادثة";
  const data = await api(`/api/conversations/${item.id}`);
  renderMessages(data.messages);
  await refreshConversations();
}

async function ensureConversation() {
  if (state.conversationId) return state.conversationId;
  const created = await api("/api/conversations", { method: "POST", body: "{}" });
  state.conversationId = created.id;
  $("#chat-title").textContent = created.title;
  return created.id;
}

async function sendMessage(event) {
  event.preventDefault();
  const text = $("#message").value.trim();
  if (!text) return;
  $("#send").disabled = true;
  try {
    const conversationId = await ensureConversation();
    addBubble("user", text, "");
    $("#message").value = "";
    const result = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({ conversation_id: conversationId, message: text, provider: $("#provider").value }),
    });
    addBubble("assistant", result.response, `المزوّد: ${result.provider || "—"}`);
    await refreshConversations();
  } catch (error) {
    addBubble("assistant", `تعذّر الإرسال: ${error.message}`, "");
  } finally {
    $("#send").disabled = false;
  }
}

async function loadSkills() {
  const data = await api("/api/skills");
  const select = $("#skill");
  select.replaceChildren();
  for (const skill of data.skills) {
    const option = document.createElement("option");
    option.value = skill.name;
    option.textContent = skill.name;
    option.title = skill.description;
    select.appendChild(option);
  }
}

function parseSkillInput(raw, name) {
  const trimmed = raw.trim();
  if (!trimmed) return {};
  if (trimmed.startsWith("{")) return JSON.parse(trimmed);
  return name === "code_review" ? { code: trimmed } : { text: trimmed };
}

async function runSkill() {
  const name = $("#skill").value;
  if (!name) return;
  const output = $("#skill-output");
  output.textContent = "جارٍ التشغيل…";
  try {
    const payload = parseSkillInput($("#skill-input").value, name);
    const result = await api(`/api/skills/${name}`, { method: "POST", body: JSON.stringify(payload) });
    output.textContent = result.output || "(بلا مخرجات)";
  } catch (error) {
    output.textContent = `خطأ: ${error.message}`;
  }
}

async function boot() {
  $("#token").value = state.token;
  $("#save-token").addEventListener("click", async () => {
    state.token = $("#token").value.trim();
    sessionStorage.setItem("si-token", state.token);
    await checkHealth();
  });
  $("#new-chat").addEventListener("click", () => {
    state.conversationId = null;
    $("#chat-title").textContent = "محادثة جديدة";
    $("#messages").replaceChildren();
    refreshConversations().catch(() => {});
  });
  $("#chat-form").addEventListener("submit", sendMessage);
  $("#run-skill").addEventListener("click", runSkill);
  await checkHealth();
}

async function checkHealth() {
  try {
    const health = await api("/api/health");
    setStatus(`متصل · ${health.version}`, "ok");
    await loadSkills();
    await refreshConversations();
  } catch (error) {
    setStatus(`غير متصل: ${error.message}`, "bad");
  }
}

boot();
