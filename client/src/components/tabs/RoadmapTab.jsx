import { useState } from 'react';
import { IMPORTANCE, LEVELS, fmtHours } from '../../lib/format.js';

export default function RoadmapTab({ a }) {
  const { roadmap, mentor } = a.result;
  const [open, setOpen] = useState(() => new Set());
  const toggle = (id) => setOpen((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  return (
    <div className="max-w-3xl">
      <p className="mb-10 text-ink-2">{roadmap.skill_count} skills to work on, about {roadmap.total_hours} hours in total. Skills are ordered so that each one comes after what it depends on.</p>
      <ol className="space-y-12">
        {roadmap.phases.map((ph, pi) => (
          <li key={ph.name} className="grid gap-x-6 sm:grid-cols-[2.5rem_minmax(0,1fr)]">
            <span className="mb-2 grid h-10 w-10 place-items-center rounded-full bg-ink text-lg font-bold text-chalk sm:mb-0">{pi + 1}</span>
            <div>
              <h2>{ph.name}<span className="ml-3 text-base font-normal text-ink-3">{fmtHours(ph.hours)}</span></h2>
              <p className="mt-1 text-ink-2">{mentor.phase_guidance?.[pi] || ph.goal}</p>
              <ul className="mt-5 divide-y divide-chalk-3 border-y border-chalk-3">
                {ph.skills.map((s) => (
                  <li key={s.skill_id}>
                    <button className="flex w-full items-center gap-3 py-3.5 text-left" aria-expanded={open.has(s.skill_id)} onClick={() => toggle(s.skill_id)}>
                      <span className="min-w-0 flex-1"><span className="block font-bold">{s.name}</span><span className="block text-sm text-ink-3">{IMPORTANCE[s.importance]} · {LEVELS[s.current_level]} to {LEVELS[s.target_level]}</span></span>
                      <span className="text-sm font-semibold text-ink-2">{fmtHours(s.hours)}</span>
                      <svg className={`h-4 w-4 text-ink-3 transition-transform ${open.has(s.skill_id) ? 'rotate-180' : ''}`} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M5 8l5 5 5-5" /></svg>
                    </button>
                    {open.has(s.skill_id) && (
                      <div className="space-y-3 pb-5 pl-0 text-sm sm:pl-1">
                        <p className="text-ink-2">{s.why}</p>
                        {s.prerequisites.length > 0 && <p><span className="font-semibold">Builds on: </span>{s.prerequisites.map((p) => p.name).join(', ')}</p>}
                        <div><p className="font-semibold">Practice</p><ul className="ml-5 list-disc text-ink-2">{s.practice.map((p, i) => <li key={i}>{p}</li>)}</ul></div>
                        <p><span className="font-semibold">You are done when: </span><span className="text-ink-2">{s.milestone}</span></p>
                        <p className="flex flex-wrap gap-x-4 gap-y-1">{s.resources.map((r) => <a key={r.url} href={r.url} target="_blank" rel="noreferrer noopener">{r.title}</a>)}</p>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
              {ph.capstone && (
                <div className="mt-5 rounded-md bg-chalk-2 p-4">
                  <p className="font-bold">{ph.capstone.title} <span className="font-normal text-ink-3">· {fmtHours(ph.capstone.hours)}</span></p>
                  <ul className="mt-1 ml-5 list-disc text-sm text-ink-2">{ph.capstone.tasks.map((t, i) => <li key={i}>{t}</li>)}</ul>
                </div>
              )}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
