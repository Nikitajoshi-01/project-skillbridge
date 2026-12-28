import { useMemo, useState } from 'react';
import { api } from '../../lib/api.js';
import { ErrorNote, Meter, Notice } from '../ui.jsx';
import { fmtDate, fmtHours, todayKey } from '../../lib/format.js';

const KIND = { learn: 'Learn', practice: 'Practice', milestone: 'Milestone', capstone: 'Interview prep' };

export default function Timetable({ a, onProgress }) {
  const { schedule } = a.result;
  const p = a.progress;
  const done = useMemo(() => new Set(p?.completedIds || []), [p]);
  const today = todayKey();
  const weeks = [...new Set(schedule.sessions.map((s) => s.week))];
  const currentWeek = schedule.sessions.find((s) => s.date >= today)?.week ?? weeks.at(-1) ?? 1;
  const [week, setWeek] = useState(currentWeek);
  const [error, setError] = useState('');
  const [pending, setPending] = useState(new Set());

  async function mark(ids, value) {
    setError('');
    setPending((s) => new Set([...s, ...ids]));
    try {
      const { progress } = await api(`/analyses/${a.id}/sessions`, { method: 'POST', body: { sessionIds: ids, done: value } });
      onProgress(progress);
    } catch (e) { setError(e.message); } finally { setPending((s) => { const n = new Set(s); ids.forEach((i) => n.delete(i)); return n; }); }
  }

  const todays = schedule.sessions.filter((s) => s.date === today);
  const byDay = Object.entries(schedule.sessions.filter((s) => s.week === week && !(todays.length && s.date === today)).reduce((m, s) => { (m[s.date] ||= []).push(s); return m; }, {}));
  const weekStat = p?.weeks.find((w) => w.week === week);
  const skillPct = Object.fromEntries((p?.skills || []).map((s) => [s.skill_id, s.percent]));

  return (
    <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_280px]">
      <div className="min-w-0">
        {!schedule.fits && (
          <Notice tone="warn" className="mb-6">
            This timetable covers {schedule.coverage_percent}% of the {schedule.required_hours}h plan in {schedule.weeks} weeks. At {schedule.effective_hours_per_week}h a week you would need about {schedule.weeks_needed} weeks.
            {schedule.overflow.length > 0 && <> Not yet scheduled: {schedule.overflow.slice(0, 5).map((o) => o.skill_name).join(', ')}{schedule.overflow.length > 5 ? '…' : ''}.</>}
          </Notice>
        )}
        <ErrorNote className="mb-4">{error}</ErrorNote>

        {todays.length > 0 && (
          <section className="mb-10 border-l-4 border-span pl-5" aria-labelledby="today">
            <h2 id="today" className="mb-3 text-xl">Today</h2>
            <SessionList sessions={todays} done={done} pending={pending} onToggle={mark} skillPct={skillPct} />
          </section>
        )}

        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <h2>Week {week} <span className="text-base font-normal text-ink-3">of {weeks.length}</span></h2>
          <div className="flex items-center gap-1">
            <button className="btn-ghost px-3 py-1.5" disabled={week <= weeks[0]} onClick={() => setWeek(week - 1)} aria-label="Previous week">Previous</button>
            <button className="btn-ghost px-3 py-1.5" disabled={week >= weeks.at(-1)} onClick={() => setWeek(week + 1)} aria-label="Next week">Next</button>
          </div>
        </div>
        {weekStat && <div className="mb-6 flex items-center gap-3 text-sm text-ink-2"><Meter value={weekStat.percent} className="max-w-xs" />{fmtHours(weekStat.done)} of {fmtHours(weekStat.total)}</div>}

        {byDay.length === 0 && <p className="text-ink-2">Nothing scheduled this week.</p>}
        <div className="space-y-8">
          {byDay.map(([date, list]) => {
            const allDone = list.every((s) => done.has(s.id));
            return (
              <section key={date} aria-label={fmtDate(date)}>
                <div className="mb-1 flex items-baseline justify-between border-b border-chalk-3 pb-1.5">
                  <h3 className={date === today ? 'text-span-dark' : ''}>{fmtDate(date)}{date === today && ' · today'}</h3>
                  <button className="btn-quiet" onClick={() => mark(list.map((s) => s.id), !allDone)}>{allDone ? 'Undo day' : 'Mark day done'}</button>
                </div>
                <SessionList sessions={list} done={done} pending={pending} onToggle={mark} skillPct={skillPct} overdue={date < today} />
              </section>
            );
          })}
        </div>
      </div>

      <aside className="space-y-8 lg:sticky lg:top-6 lg:self-start" aria-label="Progress summary">
        <div>
          <p className="tnum text-5xl font-bold leading-none tracking-tightest">{p?.percent ?? 0}<span className="text-2xl text-ink-3">%</span></p>
          <p className="mt-1 text-sm text-ink-3">{p?.hoursDone ?? 0}h of {p?.hoursTotal ?? 0}h done</p>
          <Meter value={p?.percent ?? 0} className="mt-3" />
        </div>
        <dl className="space-y-3 text-sm">
          <div className="flex justify-between"><dt className="text-ink-2">Day streak</dt><dd className="font-bold">{p?.streak ?? 0}</dd></div>
          <div className="flex justify-between"><dt className="text-ink-2">Behind schedule</dt><dd className={`font-bold ${p?.overdue ? 'text-fault' : ''}`}>{p?.overdue ? `${p.overdueHours}h (${p.overdue} sessions)` : 'On track'}</dd></div>
          <div className="flex justify-between"><dt className="text-ink-2">Match score</dt><dd className="font-bold">{p?.readiness.baseline}% to <span className="text-span-dark">{p?.readiness.projected}%</span></dd></div>
        </dl>
        <div>
          <h3 className="mb-3 text-base">Skills</h3>
          <ul className="space-y-3">
            {(p?.skills || []).filter((s) => s.skill_id !== 'capstone').map((s) => (
              <li key={s.skill_id}>
                <div className="mb-1 flex justify-between text-sm"><span className="truncate pr-2">{s.skill_name}</span><span className="text-ink-3">{s.percent}%</span></div>
                <Meter value={s.percent} color={s.percent === 100 ? '#2E8B57' : '#0F7A82'} />
              </li>
            ))}
          </ul>
        </div>
      </aside>
    </div>
  );
}

function SessionList({ sessions, done, pending, onToggle, overdue }) {
  return (
    <ul className="divide-y divide-chalk-3">
      {sessions.map((s) => {
        const isDone = done.has(s.id);
        return (
          <li key={s.id} className="flex items-start gap-3 py-3">
            <input id={s.id} type="checkbox" checked={isDone} disabled={pending.has(s.id)} onChange={() => onToggle([s.id], !isDone)} className="mt-1 h-5 w-5 shrink-0 accent-[#0F7A82]" />
            <label htmlFor={s.id} className="min-w-0 flex-1 cursor-pointer">
              <span className={`block ${isDone ? 'text-ink-3 line-through' : 'font-semibold'}`}>{s.title}{s.part && <span className="font-normal text-ink-3"> (part {s.part})</span>}</span>
              <span className="block text-sm text-ink-3">{KIND[s.kind]} · {s.skill_name} · {fmtHours(s.hours)}{overdue && !isDone ? <span className="font-semibold text-fault"> · overdue</span> : ''}</span>
            </label>
            {s.url && <a className="shrink-0 pt-0.5 text-sm font-semibold" href={s.url} target="_blank" rel="noreferrer noopener" aria-label={`Open resource for ${s.skill_name}`}>Open</a>}
          </li>
        );
      })}
    </ul>
  );
}
