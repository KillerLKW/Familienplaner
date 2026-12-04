"use strict";

// Browser storage uses the same scheduling rules and data shape as the Pi API.
globalThis.FamilyStore = (() => {
  const key = "family.plan.v1"; // Keep existing households when upgrading to v0.2.
  const P = FamilyPlanning;
  const validId = value => typeof value === "string"
    && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
  function read() {
    let raw;
    try { raw = localStorage.getItem(key); }
    catch { throw new Error("Der Browserspeicher ist gesperrt. Bitte das Speichern von Websitedaten erlauben."); }
    if (raw === null) return {version: 2, members: [], tasks: [], routines: []};
    try {
      const state = JSON.parse(raw);
      if (![1, 2].includes(state.version) || !Array.isArray(state.members) || !Array.isArray(state.tasks)) throw new Error();
      if (state.version === 1) {
        state.version = 2;
        state.routines = [];
        state.tasks.forEach(task => { task.due = null; task.routine_id = null; });
      }
      if (!Array.isArray(state.routines)
        || !state.members.every(member => Number.isSafeInteger(member.id) && member.id > 0
          && typeof member.name === "string" && member.name.trim().length > 0 && member.name.length <= 40)
        || new Set(state.members.map(member => member.id)).size !== state.members.length
        || !state.routines.every(routine => validId(routine.id) && typeof routine.title === "string"
          && routine.title.trim().length > 0 && routine.title.length <= 140 && P.validDay(routine.first_due)
          && Array.isArray(routine.owners) && new Set(routine.owners).size === routine.owners.length
          && routine.owners.every(id => state.members.some(member => member.id === id)))
        || new Set(state.routines.map(routine => routine.id)).size !== state.routines.length
        || !state.tasks.every(task => (validId(task.id) || state.routines.some(routine =>
          routine.id === task.routine_id && P.validDay(task.due) && task.id === routine.id + "@" + task.due))
          && typeof task.title === "string" && task.title.trim().length > 0 && task.title.length <= 140
          && P.validDay(task.created) && (task.finished === null || P.validDay(task.finished))
          && (task.due === null || P.validDay(task.due))
          && (task.routine_id === null || state.routines.some(routine => routine.id === task.routine_id))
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
    const date = P.iso(new Date());
    const [route, query = ""] = path.split("?");
    const week = new URLSearchParams(query).get("week") || P.monday(date);
    if (!P.validDay(week)) throw new Error("Ungültiger Wochenbeginn.");
    const horizon = [P.addDays(date, 7), P.addDays(week, 6)].sort().pop();
    if (route === "day" && body === undefined) {
      if (P.syncRoutines(state, date, horizon)) write(state);
      return {date, members: state.members.slice().sort((a, b) => a.name.localeCompare(b.name, "de")),
        tasks: state.tasks, routines: state.routines};
    }
    if (!body || typeof body !== "object") throw new Error("Ungültige Anfrage.");
    let result;
    if (route === "members") {
      const name = label(body.name, 40);
      let member = state.members.find(item => item.name === name);
      if (!member) {
        member = {id: state.members.reduce((max, item) => Math.max(max, item.id), 0) + 1, name};
        state.members.push(member);
      }
      result = {id: member.id};
    } else if (route === "tasks") {
      if (!validId(body.id)) throw new Error("Ungültige Aufgabe.");
      const title = label(body.title, 140), owner = body.owner ?? null, due = body.due || null;
      if (owner !== null && !state.members.some(member => member.id === owner)) throw new Error("Bitte eine vorhandene Person auswählen.");
      if (due !== null && !P.validDay(due)) throw new Error("Bitte ein gültiges Datum auswählen.");
      if (![undefined, "none", "weekly"].includes(body.repeat)) throw new Error("Unbekannte Wiederholung.");
      if (body.repeat === "weekly") {
        if (!due) throw new Error("Bitte den ersten Fälligkeitstag auswählen.");
        const owners = body.owners || (owner === null ? [] : [owner]);
        if (!Array.isArray(owners) || owners.length > state.members.length
          || new Set(owners).size !== owners.length || (owners[0] ?? null) !== owner
          || !owners.every(id => state.members.some(member => member.id === id))) throw new Error("Bitte die Zuständigkeiten prüfen.");
        if (!state.routines.some(routine => routine.id === body.id)) {
          state.routines.push({id: body.id, title, first_due: due, owners});
        }
        P.syncRoutines(state, date, horizon);
      } else if (!state.tasks.some(task => task.id === body.id)) {
        state.tasks.push({id: body.id, title, owner, due, routine_id: null, created: date, finished: null, revision: 0});
      }
      result = {id: body.id};
    } else if (route === "tasks/change") {
      const task = state.tasks.find(item => item.id === body.id);
      if (!task || task.revision !== body.revision) throw new Error("Die Aufgabe wurde inzwischen geändert. Der Plan wird aktualisiert.");
      if (body.action === "claim") {
        if (task.owner !== null || task.finished !== null) throw new Error("Die Aufgabe wurde inzwischen geändert.");
        if (!state.members.some(member => member.id === body.owner)) throw new Error("Bitte eine vorhandene Person auswählen.");
        task.owner = body.owner;
      } else if (body.action === "complete") task.finished = date;
      else if (body.action === "reopen") task.finished = null;
      else throw new Error("Unbekannte Aktion.");
      task.revision += 1;
      if (task.routine_id) P.syncRoutines(state, date, [horizon, P.addDays(task.due, 7)].sort().pop());
      result = {id: task.id};
    } else throw new Error("Unbekannte Aktion.");
    write(state);
    return result;
  }
  return {
    async request(path, body) {
      if (globalThis.navigator?.locks) return navigator.locks.request(key, () => perform(path, body));
      return perform(path, body);
    }
  };
})();
