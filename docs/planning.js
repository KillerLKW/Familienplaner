"use strict";
globalThis.FamilyPlanning = (() => {
  function iso(date) {
    return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, "0"),
      String(date.getDate()).padStart(2, "0")].join("-");
  }
  const parse = day => new Date(day + "T12:00:00");
  function validDay(day) {
    return typeof day === "string" && /^\d{4}-\d{2}-\d{2}$/.test(day)
      && !Number.isNaN(parse(day).getTime()) && iso(parse(day)) === day;
  }
  function addDays(day, offset) {
    const date = parse(day);
    date.setDate(date.getDate() + offset);
    return iso(date);
  }
  function monday(day) {
    return addDays(day, -((parse(day).getDay() + 6) % 7));
  }
  function syncRoutines(state, date, through) {
    let changed = false;
    const existing = new Set(state.tasks.map(task => task.id));
    for (const routine of state.routines) {
      // Include at least the first occurrence, even if it is further in the future.
      const end = routine.first_due > through ? routine.first_due : through;
      let due = routine.first_due, index = 0;
      while (due <= end) {
        const id = routine.id + "@" + due;
        if (!existing.has(id)) {
          state.tasks.push({id, title: routine.title, due, routine_id: routine.id,
            owner: routine.owners.length ? routine.owners[index % routine.owners.length] : null,
            created: date, finished: null, revision: 0});
          existing.add(id);
          changed = true;
        }
        due = addDays(due, 7);
        index += 1;
      }
    }
    return changed;
  }
  const todayTasks = (tasks, day) => tasks.filter(task =>
    task.finished ? task.finished === day : !task.due || task.due <= day);
  const weekTasks = (tasks, start) => {
    const end = addDays(start, 6);
    return tasks.filter(task => task.due ? task.due >= start && task.due <= end
      || !task.finished && task.due < start : !task.finished);
  };
  return {iso, parse, validDay, addDays, monday, syncRoutines, todayTasks, weekTasks};
})();
