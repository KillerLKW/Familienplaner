const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(require("node:path").join(__dirname, "../web/storage.js"), "utf8");
const planning = fs.readFileSync(require("node:path").join(__dirname, "../web/planning.js"), "utf8");
const taskId = "12345678-1234-4234-8234-123456789abc";
function client(data = new Map(), date = "2026-12-04T23:59:00", options = {}) {
  const context = {localStorage: {
    getItem: key => data.get(key) ?? null,
    setItem: (key, value) => { if (options.full) throw new Error("quota"); data.set(key, value); }
  }, URLSearchParams, Date: class extends Date { constructor(...args) { super(...(args.length ? args : [date])); } }};
  if (options.locks) context.navigator = {locks: {request: async (key, action) => { options.locks.push(key); return action(); }}};
  vm.createContext(context);
  vm.runInContext(planning, context);
  vm.runInContext(source, context);
  return {...context.FamilyStore, planning: context.FamilyPlanning};
}
test("tasks and profiles persist when the app is reloaded", async () => {
  const data = new Map(), app = client(data);
  const member = await app.request("members", {name: "  Testperson  "});
  await app.request("tasks", {id: taskId, title: "Altglas", owner: member.id});
  const reloaded = await client(data).request("day");
  assert.equal(reloaded.members[0].name, "Testperson");
  assert.equal(reloaded.tasks[0].title, "Altglas");
  assert.equal(reloaded.tasks[0].owner, member.id);
});
test("retries do not duplicate a profile or task", async () => {
  const app = client();
  const first = await app.request("members", {name: "Test"});
  const second = await app.request("members", {name: "Test"});
  assert.equal(first.id, second.id);
  for (let i = 0; i < 2; i++) await app.request("tasks", {id: taskId, title: "Altglas", owner: null});
  assert.equal((await app.request("day")).tasks.length, 1);
});
test("claim, complete, reopen, and stale changes preserve ownership and revision", async () => {
  const data = new Map(), app = client(data), other = client(data);
  const member = await app.request("members", {name: "Test"});
  await app.request("tasks", {id: taskId, title: "Altglas", owner: null});
  await app.request("tasks/change", {id: taskId, revision: 0, action: "claim", owner: member.id});
  await assert.rejects(other.request("tasks/change", {id: taskId, revision: 0, action: "complete"}), /inzwischen geändert/);
  await app.request("tasks/change", {id: taskId, revision: 1, action: "complete"});
  assert.equal((await app.request("day")).tasks[0].finished, "2026-12-04");
  await app.request("tasks/change", {id: taskId, revision: 2, action: "reopen"});
  const task = (await app.request("day")).tasks[0];
  assert.equal(task.finished, null);
  assert.equal(task.revision, 3);
  assert.equal(task.owner, member.id);
});
test("at local midnight completed tasks disappear while open tasks remain", async () => {
  const data = new Map(), app = client(data);
  await app.request("tasks", {id: taskId, title: "Altglas", owner: null});
  await app.request("tasks", {id: "22345678-1234-4234-8234-123456789abc", title: "Noch offen", owner: null});
  await app.request("tasks/change", {id: taskId, revision: 0, action: "complete"});
  const tomorrow = await client(data, "2026-12-05T00:01:00").request("day");
  assert.equal(tomorrow.date, "2026-12-05");
  const visible = app.planning.todayTasks(tomorrow.tasks, tomorrow.date);
  assert.equal(visible.length, 1);
  assert.equal(visible[0].title, "Noch offen");
});
test("corrupted or unsupported data is preserved and reported", async () => {
  for (const raw of ["{broken", '{"version":3,"members":[],"tasks":[]}', '{"version":1,"members":[],"tasks":[{}]}']) {
    const data = new Map([["family.plan.v1", raw]]), app = client(data);
    await assert.rejects(app.request("members", {name: "Test"}), /nicht überschrieben/);
    assert.equal(data.get("family.plan.v1"), raw);
  }
});
test("full storage reports a failed save without changing persisted data", async () => {
  const data = new Map(), app = client(data, undefined, {full: true});
  await assert.rejects(app.request("members", {name: "Test"}), /Speichern fehlgeschlagen/);
  assert.equal(data.size, 0);
});
test("invalid owners, empty names, and unknown actions do not alter data", async () => {
  const data = new Map(), app = client(data);
  await assert.rejects(app.request("members", {name: "  "}));
  await assert.rejects(app.request("tasks", {id: taskId, title: "Altglas", owner: 999}));
  await assert.rejects(app.request("unexpected", {}));
  assert.equal(data.size, 0);
});
test("Web Locks serialize access under the same storage key", async () => {
  const locks = [], app = client(new Map(), undefined, {locks});
  await app.request("members", {name: "Test"});
  await app.request("day");
  assert.deepEqual(locks, ["family.plan.v1", "family.plan.v1"]);
});
test("v0.1 households retain all names, tasks, revisions and completions", async () => {
  const old = {version: 1, members: [{id: 7, name: "Altprofil"}], tasks: [{id: taskId,
    title: "Bisherige Aufgabe", owner: 7, created: "2026-12-01", finished: "2026-12-03", revision: 3}]};
  const data = new Map([["family.plan.v1", JSON.stringify(old)]]), app = client(data);
  await app.request("members", {name: "Neu"});
  const saved = JSON.parse(data.get("family.plan.v1"));
  assert.equal(saved.version, 2);
  assert.deepEqual(saved.tasks[0], {...old.tasks[0], due: null, routine_id: null});
  assert.equal(saved.members[0].name, "Altprofil");
});
test("weekly rotation survives completion, reload and repeated week visits", async () => {
  const data = new Map(), app = client(data);
  const anna = (await app.request("members", {name: "Anna"})).id;
  const ben = (await app.request("members", {name: "Ben"})).id;
  await app.request("tasks", {id: taskId, title: "Mülltonne", owner: anna, due: "2026-12-10", repeat: "weekly", owners: [anna, ben]});
  let state = await app.request("day?week=2026-12-07");
  const first = state.tasks.find(task => task.due === "2026-12-10");
  assert.equal(first.owner, anna);
  await app.request("tasks/change", {id: first.id, revision: first.revision, action: "complete"});
  const reloaded = client(data);
  state = await reloaded.request("day?week=2026-12-14");
  assert.equal(state.tasks.find(task => task.due === "2026-12-17").owner, ben);
  assert.equal(state.tasks.find(task => task.due === "2026-12-10").finished, "2026-12-04");
  for (let i = 0; i < 3; i++) state = await reloaded.request("day?week=2026-12-21");
  assert.equal(state.tasks.filter(task => task.due === "2026-12-24").length, 1);
  assert.equal(state.tasks.find(task => task.due === "2026-12-24").owner, anna);
  await app.request("tasks/change", {id: first.id, revision: 1, action: "reopen"});
  assert.equal((await app.request("day")).tasks.find(task => task.due === "2026-12-17").owner, ben);
});
test("the first occurrence is retained beyond the default lookahead", async () => {
  const app = client();
  await app.request("tasks", {id: taskId, title: "Später", owner: null, due: "2027-02-11", repeat: "weekly"});
  const state = await app.request("day");
  assert.equal(state.tasks[0].due, "2027-02-11");
  assert.equal(app.planning.todayTasks(state.tasks, state.date).length, 0);
});
test("overdue and undated tasks stay visible, future tasks wait for their day", async () => {
  const app = client();
  const tasks = [
    {due: "2026-12-03", finished: null}, {due: "2026-12-04", finished: null},
    {due: "2026-12-05", finished: null}, {due: null, finished: null},
    {due: "2026-12-03", finished: "2026-12-03"}];
  assert.equal(app.planning.todayTasks(tasks, "2026-12-04").length, 3);
  assert.equal(app.planning.weekTasks(tasks, "2026-12-07").length, 4);
});
test("dates and weekly intervals remain calendar-correct across DST and year changes", async () => {
  const app = client();
  assert.equal(app.planning.addDays("2027-03-25", 7), "2027-04-01");
  assert.equal(app.planning.addDays("2026-12-31", 7), "2027-01-07");
  assert.equal(app.planning.monday("2027-01-03"), "2026-12-28");
  assert.equal(app.planning.validDay("2026-02-30"), false);
  await assert.rejects(app.request("tasks", {id: taskId, title: "Müll", repeat: "weekly", due: null}));
  await assert.rejects(app.request("tasks", {id: taskId, title: "Müll", due: "2026-02-30"}));
});
