"use strict";
const $ = id => document.getElementById(id);
const P = FamilyPlanning;
let weekStart = null;
let weekView = location.hash === "#woche";
let shoppingView = location.hash === "#einkauf";
const themes = ["blue", "green", "purple", "sand", "dark", "system"];
const systemTheme = matchMedia("(prefers-color-scheme: dark)");
let theme = "blue";
try { theme = localStorage.getItem("family.theme") || "blue"; } catch {}
if (!themes.includes(theme)) theme = "blue";
function applyTheme() {
  const resolved = theme === "system" ? (systemTheme.matches ? "dark" : "blue") : theme;
  document.documentElement.dataset.colorTheme = resolved;
  $("color-theme").value = theme;
  document.querySelector('meta[name="theme-color"]').content = resolved === "dark" ? "#1c2635" : "#ffffff";
}
$("color-theme").onchange = event => {
  theme = event.target.value;
  try { localStorage.setItem("family.theme", theme); } catch {}
  applyTheme();
};
systemTheme.addEventListener("change", () => { if (theme === "system") applyTheme(); });
applyTheme();
function updateNavigation() {
  const target = ["#household", "#woche", "#einkauf"].includes(location.hash) ? location.hash : "#main-content";
  for (const link of document.querySelectorAll(".menu-link")) {
    if (link.hash === target) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}
addEventListener("hashchange", () => {
  shoppingView = location.hash === "#einkauf";
  if (location.hash !== "#household") weekView = location.hash === "#woche";
  updateNavigation();
  applyView();
  if (day.date) render();
});
updateNavigation();
let day = {members: [], tasks: [], date: ""};
const localMode = document.documentElement.dataset.storage === "local";
FamilyShopping.init(localMode);
$("storage-note").hidden = !localMode;
let actor = null;
try { actor = Number(localStorage.getItem("family.member")) || null; } catch {}
let filter = "all";
let requestNumber = 0;
let afterProfile = null;
let selectAddedPerson = false;
let taskId;
let lastSnapshot = "";

function element(tag, text, style) {
  const node = document.createElement(tag);
  if (text !== null) node.textContent = text;
  if (style) node.className = style;
  return node;
}

function showError(message) {
  const dialog = document.querySelector("dialog[open]");
  if (dialog) {
    let box = dialog.querySelector(".dialog-error");
    if (!box) {
      box = element("p", "", "dialog-error");
      box.setAttribute("role", "alert");
      dialog.append(box);
    }
    box.textContent = message;
  } else {
    $("status").hidden = false;
    $("status").textContent = message;
  }
}

async function api(path, body) {
  if (localMode) return FamilyStore.request(path, body);
  const response = await fetch("./api/" + path, body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
  });
  if (!response.ok) {
    const result = await response.json().catch(() => ({}));
    throw new Error(result.error || "Der Pi ist gerade nicht erreichbar.");
  }
  return response.json();
}

async function refresh() {
  const current = ++requestNumber;
  try {
    const next = await api("day" + (weekStart ? "?week=" + weekStart : ""));
    if (current !== requestNumber) return;
    const snapshot = JSON.stringify(next);
    if (snapshot !== lastSnapshot) {
      lastSnapshot = snapshot;
      day = next;
      render();
    }
    if ($("status").dataset.offline) {
      $("status").hidden = true;
      delete $("status").dataset.offline;
    }
  } catch (error) {
    if (current !== requestNumber) return;
    $("status").hidden = false;
    $("status").dataset.offline = "1";
    $("status").textContent = localMode ? error.message : "Verbindung zum Pi unterbrochen. Der Plan wird automatisch neu geladen.";
  }
}

async function save(button, path, body, success) {
  if (button.disabled) return;
  button.disabled = true;
  try {
    const result = await api(path, body);
    $("status").hidden = true;
    if (success) success(result);
  } catch (error) {
    showError(error instanceof TypeError ? "Speichern fehlgeschlagen. Bitte die Verbindung prüfen." : error.message);
  } finally {
    button.disabled = false;
    await refresh();
  }
}

function taskRow(task) {
  const row = element("li", null, task.finished ? "finished" : "");
  const tick = element("button", null, "tick");
  tick.setAttribute("aria-label", task.title + (task.finished ? " wieder öffnen" : " als erledigt markieren"));
  const change = (button, action, owner) => save(button, "tasks/change", {
    id: task.id, revision: task.revision, action, owner
  });
  tick.onclick = () => change(tick, task.finished ? "reopen" : "complete");
  const copy = element("div", null, "task-copy");
  const owner = day.members.find(member => member.id === task.owner);
  copy.append(element("strong", task.title), element("small", owner?.name || "Unverteilt"));
  if (task.due) {
    const due = element("small", "Fällig: " + shortDate(task.due) + (task.routine_id ? " · wöchentlich" : ""),
      !task.finished && task.due < day.date ? "overdue" : "");
    copy.append(due);
  }
  row.append(tick, copy);
  if (!task.finished && !owner) {
    const claim = element("button", "Übernehmen", "claim");
    claim.onclick = () => withProfile(() => change(claim, "claim", actor));
    row.append(claim);
  }
  return row;
}

function render() {
  if (!weekStart) weekStart = P.monday(day.date);
  const person = day.members.find(member => member.id === actor);
  if (!person) actor = null;
  $("profile").textContent = person ? person.name : "Profil wählen";
  $("heading").textContent = weekView ? "Unser Wochenplan" : "Unser Tagesplan";
  document.title = (weekView ? "Wochenplan" : "Heute") + " · Familienplaner";
  $("tasks-heading").textContent = weekView ? "Aufgaben der Woche" : "Aufgaben";
  $("date").textContent = weekView ? shortDate(weekStart) + " – " + shortDate(P.addDays(weekStart, 6)) : new Intl.DateTimeFormat("de-DE", {
    weekday: "long", day: "numeric", month: "long"
  }).format(new Date(day.date + "T12:00:00"));
  const scope = weekView ? P.weekTasks(day.tasks, weekStart) : P.todayTasks(day.tasks, day.date);
  const active = scope.filter(task => !task.finished);
  const completed = scope.length - active.length;
  $("metric-open").textContent = active.length;
  $("metric-free").textContent = active.filter(task => task.owner === null).length;
  $("metric-done").textContent = completed;
  $("metric-done-label").textContent = weekView ? "In dieser Woche erledigt" : "Heute erledigt";
  $("metric-done-hint").textContent = weekView ? "Für diese Woche geschafft" : "Für heute geschafft";
  $("summary").textContent = (active.length === 1 ? "1 offene Aufgabe" : active.length + " offene Aufgaben")
    + " · " + completed + (weekView ? " erledigt" : " heute erledigt");
  for (const button of document.querySelectorAll("[data-filter]")) {
    button.setAttribute("aria-pressed", String(button.dataset.filter === filter));
  }
  const visible = scope.filter(task =>
    filter === "all" || (filter === "mine" && actor !== null && task.owner === actor)
    || (filter === "free" && task.owner === null));
  const open = visible.filter(task => !task.finished);
  const done = visible.filter(task => task.finished);
  $("open-tasks").hidden = weekView;
  $("week-toolbar").hidden = !weekView;
  $("week-days").hidden = !weekView;
  $("open-tasks").replaceChildren(...open.sort((a, b) => (a.due || "9999").localeCompare(b.due || "9999")).map(taskRow));
  $("done-tasks").replaceChildren(...done.map(taskRow));
  $("done-section").hidden = weekView || done.length === 0;
  $("done-count").textContent = "Erledigt (" + done.length + ")";
  $("empty").hidden = weekView || open.length > 0;
  for (const [id, tasks] of [["week-backlog", visible.filter(task => !task.finished && task.due && task.due < weekStart)],
    ["week-undated", visible.filter(task => !task.due)]]) {
    $(id).hidden = !weekView || tasks.length === 0;
    $(id === "week-backlog" ? "backlog-heading" : "undated-heading").hidden = $(id).hidden;
    $(id).replaceChildren(...tasks.map(taskRow));
  }
  if (weekView) renderWeek(visible);
  $("empty-title").textContent = filter === "mine" ? "Du hast keine offenen Aufgaben"
    : filter === "free" ? "Keine unverteilten Aufgaben" : "Keine offenen Aufgaben";
  $("empty-text").textContent = filter === "all" ? "Über „＋ Aufgabe“ könnt ihr etwas eintragen."
    : "Unter „Alle“ siehst du den ganzen Tagesplan.";
  const people = day.members.map(member => {
    const row = element("li", null, "person");
    const count = active.filter(task => task.owner === member.id).length;
    const detail = element("div", null);
    detail.append(element("strong", member.name), element("small", count === 1 ? "1 offene Aufgabe" : count + " offene Aufgaben"));
    const avatar = element("span", member.name[0].toLocaleUpperCase("de"), "avatar");
    avatar.setAttribute("aria-hidden", "true");
    row.append(avatar, detail);
    return row;
  });
  $("people").replaceChildren(...(people.length ? people : [element("li", "Wer hilft im Haushalt mit?", "hint")]));
  applyView();
}

function applyView() {
  $("task-metrics").hidden = shoppingView;
  $("task-layout").hidden = shoppingView;
  $("shopping-view").hidden = !shoppingView;
  $("new-task").hidden = shoppingView;
  $("storage-note").hidden = shoppingView || !localMode;
  FamilyShopping.setActive(shoppingView);
  if (shoppingView) {
    $("heading").textContent = "Einkaufsliste";
    $("date").textContent = "Bring!";
    $("summary").textContent = localMode ? "Einkaufsliste im Heimnetz öffnen" : "Gemeinsam einkaufen";
    document.title = "Einkauf · Familienplaner";
  }
}

function shortDate(date) {
  return new Intl.DateTimeFormat("de-DE", {day: "numeric", month: "short", year: "numeric"}).format(P.parse(date));
}

function renderWeek(tasks) {
  $("week-range").textContent = shortDate(weekStart) + " – " + shortDate(P.addDays(weekStart, 6));
  $("week-days").replaceChildren(...Array.from({length: 7}, (_, index) => {
    const due = P.addDays(weekStart, index);
    const section = element("section", null, "week-day" + (due === day.date ? " is-today" : ""));
    const heading = element("h3", new Intl.DateTimeFormat("de-DE", {
      weekday: "long", day: "numeric", month: "short"
    }).format(P.parse(due)));
    const add = element("button", "+ Aufgabe", "day-add");
    add.setAttribute("aria-label", "Aufgabe für " + shortDate(due) + " hinzufügen");
    add.onclick = () => openTask(due);
    const top = element("div", null, "day-heading");
    top.append(heading, add);
    const list = element("ul", null, "tasks");
    const items = tasks.filter(task => task.due === due);
    list.append(...items.map(taskRow));
    section.append(top, ...(items.length ? [list] : [element("p", "Keine Aufgaben", "day-empty")]));
    return section;
  }));
}

function moveWeek(offset) {
  if (!day.date) return;
  weekStart = offset === null ? P.monday(day.date) : P.addDays(weekStart, offset);
  render();
  refresh();
}
$("week-prev").onclick = () => moveWeek(-7);
$("week-next").onclick = () => moveWeek(7);
$("week-today").onclick = () => moveWeek(null);

function openDialog(id) {
  const dialog = $(id);
  dialog.querySelector(".dialog-error")?.remove();
  dialog.showModal();
}

function choose(id) {
  actor = id;
  try { localStorage.setItem("family.member", id); } catch {}
  if (day.date) render();
  const callback = afterProfile;
  afterProfile = null;
  if (callback) callback();
}

function profiles(callback) {
  afterProfile = callback;
  $("profile-options").replaceChildren(...day.members.map(member => {
    const button = element("button", member.name);
    button.onclick = () => { $("profile-dialog").close(); choose(member.id); };
    return button;
  }));
  openDialog("profile-dialog");
}

function withProfile(action) { if (actor) action(); else profiles(action); }

function addPerson(selectOnSave) {
  selectAddedPerson = selectOnSave;
  $("person-form").reset();
  openDialog("person-dialog");
}

$("profile").onclick = () => profiles(null);
$("profile-new").onclick = () => { $("profile-dialog").close(); addPerson(true); };
$("new-person").onclick = () => { afterProfile = null; addPerson(!actor); };
$("person-form").onsubmit = async event => {
  event.preventDefault();
  const next = afterProfile;
  await save(event.submitter, "members", {name: $("name").value.trim()}, result => {
    $("person-dialog").close();
    if (!day.members.some(member => member.id === result.id)) {
      day.members.push({id: result.id, name: $("name").value.trim()});
    }
    if (selectAddedPerson) {
      choose(result.id);
    } else {
      afterProfile = null;
      if (next) next();
    }
  });
};

for (const button of document.querySelectorAll("[data-filter]")) {
  button.onclick = () => {
    const apply = () => { filter = button.dataset.filter; if (day.date) render(); };
    if (button.dataset.filter === "mine") withProfile(apply); else apply();
  };
}
for (const button of document.querySelectorAll(".cancel")) {
  button.onclick = () => button.closest("dialog").close();
}

function openTask(due = "") {
  // getRandomValues is available over plain HTTP on the home network.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  taskId = Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("")
    .replace(/^(........)(....)(....)(....)(............)$/, "$1-$2-$3-$4-$5");
  $("task-form").reset();
  $("owner").replaceChildren(new Option("Unverteilt", ""),
    ...day.members.map(member => new Option(member.name, member.id)));
  if (filter === "mine" && actor) $("owner").value = String(actor);
  $("due").value = due;
  updateRepeat();
  openDialog("task-dialog");
}
$("new-task").onclick = () => openTask(weekView ? weekStart : "");
function rotationOwners() {
  const owner = Number($("owner").value) || null;
  if (!owner) return [];
  return $("rotate").checked ? [owner, ...day.members.filter(member => member.id !== owner).map(member => member.id)] : [owner];
}
function updateRepeat() {
  const weekly = $("repeat").value === "weekly";
  $("due").required = weekly;
  $("due-optional").hidden = weekly;
  $("rotate-field").hidden = !weekly;
  $("rotate").disabled = !$("owner").value || day.members.length < 2;
  if ($("rotate").disabled) $("rotate").checked = false;
  $("rotation-note").hidden = !weekly;
  $("rotation-note").textContent = $("rotate").checked ? "Reihenfolge: " + rotationOwners().map(id => day.members.find(member => member.id === id).name).join(" · ")
    : $("rotate").disabled ? "Zum Wechseln mindestens zwei Personen anlegen und eine zuständige Person wählen."
    : "Ohne Wechsel bleibt jede Woche dieselbe Person zuständig.";
}
$("repeat").onchange = updateRepeat;
$("owner").onchange = updateRepeat;
$("rotate").onchange = updateRepeat;
$("task-form").onsubmit = event => {
  event.preventDefault();
  save(event.submitter, "tasks", {
    id: taskId, title: $("title").value.trim(), owner: Number($("owner").value) || null,
    due: $("due").value || null, repeat: $("repeat").value, owners: rotationOwners()
  }, () => { $("task-dialog").close(); });
};
applyView();
refresh();
setInterval(() => { if (!document.hidden) refresh(); }, 4000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
addEventListener("storage", event => {
  if (localMode && (event.key === "family.plan.v1" || event.key === null)) refresh();
});
