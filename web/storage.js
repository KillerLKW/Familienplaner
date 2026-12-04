"use strict";

// Used only by the static Pages build. The home-network version keeps its API.
globalThis.FamilyStore = (() => {
  const key = "family.plan.v1";
  const today = () => {
    const now = new Date();
    return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"),
      String(now.getDate()).padStart(2, "0")].join("-");
  };
  const validDate = value => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value);
  const validId = value => typeof value === "string"
    && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
  function read() {
    let raw;
    try { raw = localStorage.getItem(key); }
    catch { throw new Error("Der Browserspeicher ist gesperrt. Bitte das Speichern von Websitedaten erlauben."); }
    if (raw === null) return {version: 1, members: [], tasks: []};
    try {
      const state = JSON.parse(raw);
      if (state.version !== 1 || !Array.isArray(state.members) || !Array.isArray(state.tasks)
        || !state.members.every(member => Number.isSafeInteger(member.id) && member.id > 0
          && typeof member.name === "string" && member.name.trim().length > 0 && member.name.length <= 40)
        || new Set(state.members.map(member => member.id)).size !== state.members.length
        || !state.tasks.every(task => validId(task.id) && typeof task.title === "string"
          && task.title.trim().length > 0 && task.title.length <= 140 && validDate(task.created)
          && (task.finished === null || validDate(task.finished))
          && Number.isSafeInteger(task.revision) && task.revision >= 0
          && (task.owner === null || state.members.some(member => member.id === task.owner)))
        || new Set(state.tasks.map(task => task.id)).size !== state.tasks.length) throw new Error();
      return state;
    } catch { throw new Error("Die gespeicherten Daten konnten nicht gelesen werden. Sie wurden nicht überschrieben."); }
  }
  function write(state) {
    try { localStorage.setItem(key, JSON.stringify(state)); }
    catch { throw new Error("Speichern fehlgeschlagen. Bitte freien Browserspeicher und Website-Berechtigungen prüfen."); }
  }
  function label(value, limit) {
    if (typeof value !== "string" || !value.trim() || value.trim().length > limit) {
      throw new Error(`Bitte zwischen 1 und ${limit} Zeichen eingeben.`);
    }
    return value.trim();
  }
  function perform(path, body) {
    const state = read();
    const date = today();
    if (path === "day" && body === undefined) {
      return {date, members: state.members.slice().sort((a, b) => a.name.localeCompare(b.name, "de")),
        tasks: state.tasks.filter(task => task.finished === null || task.finished === date)};
    }
    if (!body || typeof body !== "object") throw new Error("Ungültige Anfrage.");
    let result;
    if (path === "members") {
      const name = label(body.name, 40);
      let member = state.members.find(item => item.name === name);
      if (!member) {
        member = {id: state.members.reduce((max, item) => Math.max(max, item.id), 0) + 1, name};
        state.members.push(member);
      }
      result = {id: member.id};
    } else if (path === "tasks") {
      if (!validId(body.id)) throw new Error("Ungültige Aufgabe.");
      const title = label(body.title, 140);
      const owner = body.owner ?? null;
      if (owner !== null && !state.members.some(member => member.id === owner)) {
        throw new Error("Bitte eine vorhandene Person auswählen.");
      }
      if (!state.tasks.some(task => task.id === body.id)) {
        state.tasks.push({id: body.id, title, owner, created: date, finished: null, revision: 0});
      }
      result = {id: body.id};
    } else if (path === "tasks/change") {
      const task = state.tasks.find(item => item.id === body.id);
      if (!task || task.revision !== body.revision) {
        throw new Error("Die Aufgabe wurde inzwischen geändert. Der Plan wird aktualisiert.");
      }
      if (body.action === "claim") {
        if (task.owner !== null || task.finished !== null) throw new Error("Die Aufgabe wurde inzwischen geändert.");
        if (!state.members.some(member => member.id === body.owner)) throw new Error("Bitte eine vorhandene Person auswählen.");
        task.owner = body.owner;
      } else if (body.action === "complete") task.finished = date;
      else if (body.action === "reopen") task.finished = null;
      else throw new Error("Unbekannte Aktion.");
      task.revision += 1;
      result = {id: task.id};
    } else throw new Error("Unbekannte Aktion.");
    write(state);
    return result;
  }
  return {
    async request(path, body) {
      // Serialize read/change/write across tabs when the browser supports Web Locks.
      if (globalThis.navigator?.locks) {
        return navigator.locks.request(key, () => perform(path, body));
      }
      return perform(path, body);
    }
  };
})();
