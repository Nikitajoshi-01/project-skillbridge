import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api.js';
import { ErrorNote, Meter, Spinner, useAsync } from '../components/ui.jsx';
import { fmtDate } from '../lib/format.js';

export default function Plans() {
  const [tick, setTick] = useState(0);
  const { data, loading, error } = useAsync(() => api('/analyses'), [tick]);
  const list = data?.analyses || [];
  return (
    <div className="max-w-3xl">
      <h1 className="mb-8">My plans</h1>
      <ErrorNote>{error?.message}</ErrorNote>
      {loading && <Spinner className="h-5 w-5" />}
      {!loading && !list.length && <p className="text-ink-2">No plans yet. <Link to="/">Start with your resume</Link>.</p>}
      <ul className="divide-y divide-chalk-3 border-y border-chalk-3">
        {list.map((a) => (
          <li key={a.id} className="flex items-center gap-4 py-4">
            <Link to={`/analysis/${a.id}`} className="min-w-0 flex-1 text-ink no-underline">
              <span className="block truncate text-lg font-bold">{a.company === 'Generic' ? a.role : `${a.company} ${a.role}`}</span>
              <span className="block text-sm text-ink-3">{fmtDate(a.createdAt, { day: 'numeric', month: 'short', year: 'numeric' })} · {a.resumeName}</span>
              {a.status === 'ready' && <span className="mt-2 flex items-center gap-3 text-sm text-ink-2"><span className="w-28 shrink-0">{a.score}% match</span><Meter value={a.progress} className="max-w-[200px]" /><span>{a.progress}% done</span></span>}
              {a.status === 'processing' && <span className="text-sm text-span-dark">Analyzing…</span>}
              {a.status === 'failed' && <span className="text-sm text-fault">{a.error}</span>}
            </Link>
            <button className="btn-quiet" aria-label={`Delete plan for ${a.role}`} onClick={async () => { if (confirm('Delete this plan and its progress?')) { await api(`/analyses/${a.id}`, { method: 'DELETE' }); setTick((t) => t + 1); } }}>Delete</button>
          </li>
        ))}
      </ul>
    </div>
  );
}
