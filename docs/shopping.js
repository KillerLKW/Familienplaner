"use strict";
globalThis.FamilyShopping = (() => {
  const $ = id => document.getElementById(id);
  let local = true, active = false, busy = false, snapshot = null, serial = 0;
  let pendingAdd = null, writeError = "";
  const pendingComplete = new Map();
  function uuid() {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    return Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("")
      .replace(/^(........)(....)(....)(....)(............)$/, "$1-$2-$3-$4-$5");
  }
  function node(tag, text, className) {
    const result = document.createElement(tag);
    if (text) result.textContent = text;
    if (className) result.className = className;
    return result;
  }
  function controls() {
    $("shopping-refresh").disabled = busy;
    $("shopping-add").disabled = busy || !snapshot?.can_write;
    for (const button of $("shopping-items").querySelectorAll("button")) button.disabled = busy || !snapshot?.can_write;
  }
  function render() {
    if (!snapshot) return;
    const configured = snapshot.configured;
    $("shopping-heading").textContent = snapshot.list_name || "Bring! Einkaufsliste";
    $("shopping-form").hidden = !configured;
    $("shopping-info").hidden = configured;
    $("shopping-info").textContent = local
      ? "Bring! wird über den Familienplaner im Heimnetz verbunden. Diese GitHub-Seite hat keine Verbindung zu deiner Bring!-Liste."
      : "Die Bring!-Verbindung ist auf deinem Heimserver noch nicht eingerichtet.";
    $("shopping-refresh").hidden = local;
    $("shopping-pi").hidden = !local;
    $("shopping-sync").textContent = snapshot.fetched_at
      ? "Letzter Abruf: " + new Intl.DateTimeFormat("de-DE", {dateStyle:"short", timeStyle:"short"}).format(new Date(snapshot.fetched_at)) + (snapshot.stale ? " · nicht aktuell" : " · aktuell")
      : configured ? "Noch kein erfolgreicher Abruf" : local ? "GitHub-Version · Bring! auf dem Pi nutzen" : "Noch nicht verbunden";
    const message = writeError || snapshot.error || "";
    $("shopping-error").hidden = !message;
    $("shopping-error").textContent = message;
    function row(item, done) {
      const li = node("li", null, done ? "finished" : "");
      const copy = node("div", null, "task-copy");
      copy.append(node("strong", item.name));
      if (item.spec) copy.append(node("small", item.spec));
      if (pendingComplete.has(item.id)) copy.append(node("small", "Änderung nicht bestätigt – bitte prüfen.", "overdue"));
      if (!done) {
        const tick = node("button", null, "tick");
        tick.setAttribute("aria-label", item.name + " als gekauft markieren");
        tick.onclick = () => complete(item.id);
        li.append(tick);
      }
      li.append(copy);
      return li;
    }
    $("shopping-items").replaceChildren(...snapshot.items.map(item => row(item, false)));
    $("shopping-recent").replaceChildren(...snapshot.recent.slice(0, 20).map(item => row(item, true)));
    $("shopping-recent-section").hidden = !configured || snapshot.recent.length === 0;
    $("shopping-empty").hidden = !configured || !snapshot.fetched_at || snapshot.items.length > 0;
    controls();
  }
  async function request(path, body) {
    const response = await fetch("./api/" + path, body === undefined ? {} : {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)
    });
    const data = await response.json();
    return {ok:response.ok, data};
  }
  async function refresh(force = false) {
    if (local || busy || !active) return;
    const current = ++serial;
    busy = true;
    controls();
    try {
      const result = await request("shopping" + (force ? "?refresh=1" : ""));
      if (current !== serial) return;
      if (!result.ok) throw new Error();
      snapshot = result.data;
      if (!snapshot.stale) {
        for (const id of pendingComplete.keys()) {
          if (!snapshot.items.some(item => item.id === id)) pendingComplete.delete(id);
        }
        if (pendingAdd && [...snapshot.items, ...snapshot.recent].some(item => item.id === pendingAdd.id)) {
          $("shopping-form").reset();
          pendingAdd = null;
        }
        if (!pendingAdd && pendingComplete.size === 0) writeError = "";
      }
      render();
    } catch {
      if (snapshot) snapshot = {...snapshot, stale:true, can_write:false, error:"Der Heimserver ist nicht erreichbar. Der letzte Abruf bleibt sichtbar."};
      else snapshot = {configured:false, items:[], recent:[], fetched_at:null, stale:true, can_write:false, error:"Der Heimserver ist gerade nicht erreichbar. Bitte erneut abrufen."};
      render();
    } finally { busy = false; controls(); }
  }
  async function change(body, success) {
    if (busy || !snapshot?.can_write) return;
    busy = true;
    ++serial;
    controls();
    writeError = "";
    try {
      const result = await request("shopping/change", body);
      if (result.data.shopping) snapshot = result.data.shopping;
      if (!result.ok || !result.data.ok) throw new Error(result.data.error || "Änderung nicht bestätigt. Bitte erneut abrufen.");
      success();
      if (snapshot.stale) writeError = "Änderung an Bring! gesendet. Der neue Stand konnte noch nicht abgerufen werden.";
    } catch (error) {
      writeError = error instanceof TypeError ? "Änderung nicht bestätigt. Bitte die Verbindung prüfen und erneut abrufen." : error.message;
      snapshot = {...snapshot, stale:true, can_write:false};
    } finally { busy = false; render(); }
  }
  function complete(id) {
    const requestId = pendingComplete.get(id) || uuid();
    pendingComplete.set(id, requestId);
    return change({request_id:requestId, action:"complete", id}, () => pendingComplete.delete(id));
  }
  function init(browserLocal) {
    local = browserLocal;
    if (local) {
      snapshot = {configured:false, items:[], recent:[], fetched_at:null, stale:true, can_write:false};
      render();
    }
    $("shopping-refresh").onclick = () => refresh(true);
    $("shopping-form").onsubmit = event => {
      event.preventDefault();
      const name = $("shopping-name").value.trim(), spec = $("shopping-spec").value.trim();
      if (!pendingAdd || pendingAdd.name !== name || pendingAdd.spec !== spec) {
        const id = uuid();
        pendingAdd = {request_id:id, id, action:"add", name, spec};
      }
      change(pendingAdd, () => { $("shopping-form").reset(); pendingAdd = null; });
    };
    setInterval(() => { if (!document.hidden) refresh(); }, 30000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(true); });
  }
  function setActive(value) {
    const changed = active !== value;
    active = value;
    if (active && changed) refresh(true);
  }
  return {init, setActive};
})();
