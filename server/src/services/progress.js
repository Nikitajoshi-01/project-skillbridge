const WEIGHT = { must: 3, should: 2, nice: 1 };

const dayKey = (d) => new Date(d).toISOString().slice(0, 10);

/** Derive progress metrics from the stored plan and the set of completed session ids. */
export function computeProgress(analysis, now = new Date()) {
  const result = analysis.result;
  if (!result?.schedule) return null;
  const sessions = result.schedule.sessions;
  const raw = analysis.completedAt;
  const done = new Map(raw instanceof Map ? raw : Object.entries(raw || {}));
  const totalHours = sessions.reduce((a, s) => a + s.hours, 0);
  const doneHours = sessions.filter((s) => done.has(s.id)).reduce((a, s) => a + s.hours, 0);

  const bySkill = new Map();
  for (const s of sessions) {
    const e = bySkill.get(s.skill_id) || { skill_id: s.skill_id, skill_name: s.skill_name, total: 0, done: 0, sessions: 0, sessionsDone: 0 };
    e.total += s.hours; e.sessions += 1;
    if (done.has(s.id)) { e.done += s.hours; e.sessionsDone += 1; }
    bySkill.set(s.skill_id, e);
  }
  const skills = [...bySkill.values()].map((e) => ({ ...e, total: +e.total.toFixed(2), done: +e.done.toFixed(2), percent: e.total ? Math.round((100 * e.done) / e.total) : 0 }));

  const byWeek = new Map();
  for (const s of sessions) {
    const e = byWeek.get(s.week) || { week: s.week, total: 0, done: 0 };
    e.total += s.hours;
    if (done.has(s.id)) e.done += s.hours;
    byWeek.set(s.week, e);
  }
  const weeks = [...byWeek.values()].map((e) => ({ ...e, total: +e.total.toFixed(2), done: +e.done.toFixed(2), percent: e.total ? Math.round((100 * e.done) / e.total) : 0 }));

  // streak: consecutive calendar days (ending today or yesterday) with at least one completed session
  const completedDays = new Set([...done.values()].map(dayKey));
  let streak = 0;
  const cursor = new Date(now);
  if (!completedDays.has(dayKey(cursor))) cursor.setUTCDate(cursor.getUTCDate() - 1);
  while (completedDays.has(dayKey(cursor))) { streak += 1; cursor.setUTCDate(cursor.getUTCDate() - 1); }

  // projected readiness: each skill's remaining gap shrinks in proportion to the share of its plan completed
  const pct = new Map(skills.map((s) => [s.skill_id, s.percent / 100]));
  let w = 0, got = 0, base = 0;
  for (const it of result.gap.items) {
    const weight = WEIGHT[it.importance] || 1;
    const f = pct.get(it.skill_id) || 0;
    const cov = Math.min(1, it.coverage + (1 - it.coverage) * f);
    w += weight; got += weight * cov; base += weight * it.coverage;
  }
  const today = dayKey(now);
  const overdue = sessions.filter((s) => s.date < today && !done.has(s.id));
  return {
    percent: totalHours ? Math.round((100 * doneHours) / totalHours) : 0,
    hoursDone: +doneHours.toFixed(1), hoursTotal: +totalHours.toFixed(1),
    sessionsDone: done.size, sessionsTotal: sessions.length,
    streak, skills, weeks,
    readiness: { baseline: w ? Math.round((100 * base) / w) : 0, projected: w ? Math.round((100 * got) / w) : 0 },
    today: sessions.filter((s) => s.date === today).map((s) => ({ ...s, done: done.has(s.id) })),
    overdue: overdue.length,
    overdueHours: +overdue.reduce((a, s) => a + s.hours, 0).toFixed(1),
    completedIds: [...done.keys()],
  };
}
