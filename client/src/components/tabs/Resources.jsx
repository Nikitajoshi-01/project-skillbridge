import { useState } from 'react';
import { fmtHours } from '../../lib/format.js';

const TYPES = { course: 'Course', docs: 'Documentation', practice: 'Practice', book: 'Book', article: 'Article', video: 'Video', tool: 'Tool' };

export default function Resources({ a }) {
  const { resources, roadmap } = a.result;
  const [onlyFree, setOnlyFree] = useState(false);
  const phases = roadmap.phases.map((p) => ({ name: p.name, ids: new Set(p.skills.map((s) => s.skill_id)) }));
  return (
    <div className="max-w-3xl">
      <div className="mb-8 flex flex-wrap items-center justify-between gap-3">
        <p className="text-ink-2">Chosen for each skill in your roadmap, in the order you will need them.</p>
        <label className="flex cursor-pointer items-center gap-2 text-sm font-semibold"><input type="checkbox" className="h-4 w-4 accent-[#0F7A82]" checked={onlyFree} onChange={(e) => setOnlyFree(e.target.checked)} />Free only</label>
      </div>
      {phases.map((ph) => {
        const rows = resources.filter((r) => ph.ids.has(r.skill_id));
        if (!rows.length) return null;
        return (
          <section key={ph.name} className="mb-12">
            <h2 className="mb-2">{ph.name}</h2>
            {rows.map((r) => {
              const list = r.resources.filter((x) => !onlyFree || x.free);
              return (
                <div key={r.skill_id} className="border-t border-chalk-3 py-4">
                  <p className="font-bold">{r.skill_name} <span className="font-normal text-ink-3">· about {fmtHours(r.hours)}</span></p>
                  {list.length === 0 ? <p className="text-sm text-ink-3">No free resource listed for this skill.</p> : (
                    <ul className="mt-2 space-y-1.5">
                      {list.map((x) => (
                        <li key={x.url} className="flex flex-wrap items-baseline gap-x-3">
                          <a href={x.url} target="_blank" rel="noreferrer noopener" className="font-semibold">{x.title}</a>
                          <span className="text-sm text-ink-3">{TYPES[x.type] || x.type}{x.free ? '' : ' (paid)'}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                  {r.milestone && <p className="mt-2 text-sm text-ink-2"><span className="font-semibold">Goal: </span>{r.milestone}</p>}
                </div>
              );
            })}
          </section>
        );
      })}
    </div>
  );
}
