const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(require("node:path").join(__dirname, "../web/storage.js"), "utf8");
const taskId = "12345678-1234-4234-8234-123456789abc";
function client(data = new Map(), date = "2026-12-04T23:59:00", options = {}) {
  const context = {localStorage: {
    getItem: key => data.get(key) ?? null,
    setItem: (key, value) => { if (options.full) throw new Error("quota"); data.set(key, value); }
  }, Date: class extends Date { constructor() { super(date); } }};
  if (options.locks) context.navigator = {locks: {request: async (key, action) => { options.locks.push(key); return action(); }}};
  vm.createContext(context);
  vm.runInContext(source, context);
  return context.FamilyStore;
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
  assert.equal(tomorrow.tasks.length, 1);
  assert.equal(tomorrow.tasks[0].title, "Noch offen");
});
test("corrupted or unsupported data is preserved and reported", async () => {
  for (const raw of ["{broken", '{"version":2,"members":[],"tasks":[]}', '{"version":1,"members":[],"tasks":[{}]}']) {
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
