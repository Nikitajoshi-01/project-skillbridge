import { useState } from 'react';
import Ruler from '../Ruler.jsx';
import { IMPORTANCE, LEVELS, STATUS } from '../../lib/format.js';

const GROUPS = [['missing', 'Not on your resume yet'], ['partial', 'Partly there'], ['strong', 'Already at target']];

export default function GapTab({ a }) {
  const { gap, profile } = a.result;
  const [filter, setFilter] = useState('all');
  const items = gap.items.filter((i) => filter === 'all' || i.importance === filter);
  return (
    <div className="space-y-12">
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filter by importance">
        {[['all', 'All'], ['must', 'Must-have'], ['should', 'Should-have'], ['nice', 'Nice-to-have']].map(([k, l]) => (
          <button key={k} aria-pressed={filter === k} onClick={() => setFilter(k)} className={`rounded-full border px-3.5 py-1.5 text-sm font-semibold ${filter === k ? 'border-ink bg-ink text-chalk' : 'border-chalk-3 text-ink-2 hover:bg-chalk-2'}`}>{l}</button>
        ))}
        <span className="hint ml-2">The tick on each ruler marks the level the role expects.</span>
      </div>

      {GROUPS.map(([status, title]) => {
        const rows = items.filter((i) => i.status === status);
        if (!rows.length) return null;
        return (
          <section key={status} aria-labelledby={`g-${status}`}>
            <h2 id={`g-${status}`} className="mb-1 flex items-center gap-3">{title}<span className={`chip ${STATUS[status].soft}`}>{rows.length}</span></h2>
            <ul className="divide-y divide-chalk-3 border-t border-chalk-3">
              {rows.map((i) => (
                <li key={i.req_id} className="grid gap-x-8 gap-y-2 py-4 sm:grid-cols-[minmax(0,1fr)_240px] sm:items-center">
                  <div className="min-w-0">
                    <p className="font-bold">{i.name}{i.origin === 'company' && <span className="chip ml-2 bg-span-soft text-span-dark">Raised for this company</span>}</p>
                    <p className="text-sm text-ink-3">{IMPORTANCE[i.importance]} · {i.category}{i.alternatives.length > 1 ? ` · any of: ${i.alternatives.length}` : ''}</p>
                    {i.evidence?.length > 0 && <p className="mt-1 text-sm text-ink-2">On your resume: {i.evidence.join('; ')}</p>}
                  </div>
                  <div>
                    <Ruler have={i.have} need={i.need} status={i.status} />
                    <p className="mt-1 flex justify-between text-xs text-ink-3"><span>You: {LEVELS[i.have]}</span><span>Target: {LEVELS[i.need]}</span></p>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        );
      })}

      {gap.extras.length > 0 && (
        <section>
          <h2 className="mb-2">Also on your resume</h2>
          <p className="hint mb-3">Skills the role did not ask for, but that still count in your favour.</p>
          <p className="max-w-3xl text-ink-2">{gap.extras.map((e) => e.name).join(', ')}</p>
        </section>
      )}

      {profile.other_skills?.length > 0 && (
        <section>
          <h2 className="mb-2">Not tracked by SkillBridge</h2>
          <p className="hint mb-3">Found on your resume but not part of the skill library, so they are not scored.</p>
          <p className="max-w-3xl text-ink-2">{profile.other_skills.join(', ')}</p>
        </section>
      )}
    </div>
  );
}
