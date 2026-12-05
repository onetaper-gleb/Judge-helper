"use strict";
const $ = (id) => document.getElementById(id);
let state = {csrf: "", user: null, register: false, participants: [], results: [], tab: "participants"};
const fmt = (n) => n == null ? "—" : Number(n).toFixed(2);

function message(text, success = false) {
  $("message").textContent = text;
  $("message").classList.toggle("success", success);
  $("message").hidden = !text;
}
async function api(path, method = "GET", body) {
  const response = await fetch(path, {method, headers: {"X-CSRF-Token": state.csrf, ...(body === undefined ? {} : {"Content-Type": "application/json"})}, ...(body === undefined ? {} : {body: JSON.stringify(body)})});
  const data = response.status === 204 ? {} : await response.json();
  if (!response.ok) throw new Error(data.error || "Не удалось выполнить запрос.");
  return data;
}
async function session() {
  const data = await api("/api/session");
  state.csrf = data.csrf_token;
  state.user = data.user;
  $("auth-view").hidden = !!state.user;
  $("workspace").hidden = !state.user;
  $("account").hidden = !state.user;
  $("header-note").hidden = !!state.user;
  $("account-email").textContent = state.user?.email || "";
}
function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function button(text, cls, action) {
  const el = node("button", text, `button ${cls}`);
  el.type = "button";
  el.addEventListener("click", action);
  return el;
}
function openParticipant(p = null) {
  $("participant-form").reset();
  $("participant-id").value = p?.id || "";
  $("first-name").value = p?.first_name || "";
  $("last-name").value = p?.last_name || "";
  $("participant-category").value = p?.category || "Дети";
  $("comment").value = p?.comment || "";
  $("participant-dialog-title").textContent = p ? "Редактировать участника" : "Новый участник";
  $("participant-error").hidden = true;
  $("participant-dialog").showModal();
  $("first-name").focus();
}
function openScore(p) {
  $("score-form").reset();
  $("score-id").value = p.id;
  $("score-participant").textContent = `${p.last_name} ${p.first_name} · ${p.category}`;
  $("technique").value = p.technique ?? "";
  $("artistry").value = p.artistry ?? "";
  $("score-error").hidden = true;
  $("score-dialog").showModal();
  $("technique").focus();
}
function openDelete(p) {
  $("delete-id").value = p.id;
  $("delete-name").textContent = `${p.last_name} ${p.first_name}`;
  $("delete-error").hidden = true;
  $("delete-dialog").showModal();
}
function renderParticipants() {
  const filter = $("category-filter").value;
  const items = state.participants.filter(p => !filter || p.category === filter);
  $("participants-list").replaceChildren();
  $("participants-empty").hidden = items.length > 0;
  for (const p of items) {
    const card = node("article", undefined, "participant-card");
    const head = node("div", undefined, "card-heading");
    const avatar = node("span", `${p.first_name[0]}${p.last_name[0]}`, "avatar");
    avatar.setAttribute("aria-hidden", "true");
    const name = node("div");
    name.append(node("h3", `${p.last_name} ${p.first_name}`, "card-name"), node("span", p.category, "badge"));
    head.append(avatar, name); card.append(head);
    if (p.comment) card.append(node("p", p.comment, "card-comment"));
    const score = node("div", undefined, "card-score");
    for (const [label, value, cls] of [["Техника", p.technique, ""], ["Артистизм", p.artistry, ""], ["Итого", p.total, "total"]]) {
      const item = node("span", label, cls); item.append(node("b", fmt(value))); score.append(item);
    }
    const actions = node("div", undefined, "card-actions");
    actions.append(button(p.total == null ? "Выставить оценки" : "Изменить оценки", "primary", () => openScore(p)), button("Редактировать", "secondary", () => openParticipant(p)), button("Удалить", "ghost delete-button", () => openDelete(p)));
    card.append(score, actions); $("participants-list").append(card);
  }
}
function renderResults() {
  $("results-body").replaceChildren(); $("chart").replaceChildren();
  $("results-empty").hidden = state.results.length > 0;
  $("download-protocol").hidden = state.tab !== "results" || !state.results.length;
  $("download-protocol").href = "/api/protocol.pdf?category=" + encodeURIComponent($("category-filter").value);
  for (const p of state.results) {
    const tr = node("tr");
    for (const value of [p.rank, `${p.last_name} ${p.first_name}`, p.category, fmt(p.technique), fmt(p.artistry), fmt(p.total)]) tr.append(node("td", value));
    $("results-body").append(tr);
  }
  for (const p of state.results.slice(0, 20)) {
    const row = node("div", undefined, "chart-row");
    const bar = node("progress"); bar.max = 10; bar.value = p.total;
    bar.setAttribute("aria-label", `${p.last_name} ${p.first_name}: ${fmt(p.total)} балла`);
    row.append(node("span", `${p.last_name} ${p.first_name}`), bar, node("strong", fmt(p.total)));
    $("chart").append(row);
  }
}
async function loadResults() {
  const params = new URLSearchParams({category: $("category-filter").value, sort: $("sort-results").value});
  state.results = (await api(`/api/results?${params}`)).results;
  renderResults();
}
async function loadNotifications() {
  const data = await api("/api/notifications");
  $("notifications-enabled").checked = data.enabled;
  $("notifications-list").replaceChildren();
  $("notifications-empty").hidden = data.notifications.length > 0;
  const unread = data.notifications.filter(n => !n.is_read).length;
  $("notification-count").textContent = unread || "";
  for (const n of data.notifications) {
    const li = node("li", n.message, n.is_read ? "" : "unread");
    const time = node("time", new Date(n.created_at).toLocaleString("ru-RU"));
    time.dateTime = n.created_at; li.append(time); $("notifications-list").append(li);
  }
}
async function refresh() {
  state.participants = (await api("/api/participants")).participants;
  const scored = state.participants.filter(p => p.total != null);
  $("stat-participants").textContent = state.participants.length;
  $("stat-scored").textContent = scored.length;
  $("stat-pending").textContent = state.participants.length - scored.length;
  $("stat-average").textContent = scored.length ? fmt(scored.reduce((s,p) => s + Number(p.total), 0) / scored.length) : "—";
  renderParticipants();
  await loadResults(); await loadNotifications();
}
function showTab(tab) {
  state.tab = tab;
  for (const t of ["participants", "results", "notifications"]) {
    $(`${t}-panel`).hidden = t !== tab;
    $(`tab-${t}`).classList.toggle("active", t === tab);
    $(`tab-${t}`).setAttribute("aria-pressed", String(t === tab));
  }
  $("sort-control").hidden = tab !== "results";
  $("category-filter").closest(".toolbar").hidden = tab === "notifications";
  renderResults();
}
function submit(formId, errorId, action) {
  $(formId).addEventListener("submit", async event => {
    event.preventDefault();
    const submitter = event.submitter; if (submitter) submitter.disabled = true;
    try { await action(); }
    catch (error) {
      if (errorId) { $(errorId).textContent = error.message; $(errorId).hidden = false; }
      else message(error.message);
    } finally { if (submitter) submitter.disabled = false; }
  });
}
$("auth-toggle").addEventListener("click", () => {
  state.register = !state.register;
  $("auth-title").textContent = state.register ? "Новый аккаунт судьи" : "Вход для судьи";
  $("auth-description").textContent = state.register ? "Создайте аккаунт для работы с соревнованиями." : "Войдите, чтобы открыть ваши соревнования.";
  $("auth-submit").textContent = state.register ? "Создать аккаунт" : "Войти";
  $("auth-toggle").textContent = state.register ? "Уже есть аккаунт? Войти" : "Нет аккаунта? Зарегистрироваться";
  $("password-hint").hidden = !state.register;
  $("password").autocomplete = state.register ? "new-password" : "current-password";
  $("password").minLength = state.register ? 10 : 1;
  message("");
});
submit("auth-form", null, async () => {
  await api(state.register ? "/auth/register" : "/auth/login", "POST", {email: $("email").value, password: $("password").value});
  $("password").value = ""; message(""); await session(); await refresh();
});
$("logout").addEventListener("click", async () => {
  try { await api("/auth/logout", "POST", {}); await session(); message(""); state.participants = []; state.results = []; showTab("participants"); }
  catch (e) { message(e.message); }
});
$("add-participant").addEventListener("click", () => openParticipant());
$("add-first").addEventListener("click", () => openParticipant());
document.querySelectorAll(".close-dialog").forEach(b => b.addEventListener("click", () => b.closest("dialog").close()));
submit("participant-form", "participant-error", async () => {
  const id = $("participant-id").value;
  await api(`/api/participants${id ? "/" + id : ""}`, id ? "PATCH" : "POST", {first_name: $("first-name").value, last_name: $("last-name").value, category: $("participant-category").value, comment: $("comment").value});
  $("participant-dialog").close(); await refresh(); message(id ? "Карточка обновлена." : "Участник добавлен.", true);
});
submit("score-form", "score-error", async () => {
  await api(`/api/participants/${$("score-id").value}/score`, "PUT", {technique: $("technique").value, artistry: $("artistry").value});
  $("score-dialog").close(); await refresh(); message("Оценки сохранены. Результаты пересчитаны.", true);
});
submit("delete-form", "delete-error", async () => {
  await api(`/api/participants/${$("delete-id").value}`, "DELETE");
  $("delete-dialog").close(); await refresh(); message("Участник удалён.", true);
});
for (const tab of ["participants", "results", "notifications"]) $(`tab-${tab}`).addEventListener("click", () => showTab(tab));
$("category-filter").addEventListener("change", async () => { try { renderParticipants(); await loadResults(); } catch(e) { message(e.message); } });
$("sort-results").addEventListener("change", () => loadResults().catch(e => message(e.message)));
$("notifications-enabled").addEventListener("change", async () => {
  try { await api("/api/notifications/settings", "PATCH", {enabled: $("notifications-enabled").checked}); await loadNotifications(); }
  catch(e) { message(e.message); $("notifications-enabled").checked = !$("notifications-enabled").checked; }
});
$("read-notifications").addEventListener("click", async () => { try { await api("/api/notifications/read", "POST", {}); await loadNotifications(); } catch(e) { message(e.message); } });
session().then(() => state.user ? refresh() : null).catch(e => message("Не удалось загрузить приложение: " + e.message));
