import { useCallback, useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { api } from '../lib/api.js';
import { ErrorNote, Spinner, useInterval } from '../components/ui.jsx';
import Overview from '../components/tabs/Overview.jsx';
import GapTab from '../components/tabs/GapTab.jsx';
import RoadmapTab from '../components/tabs/RoadmapTab.jsx';
import Timetable from '../components/tabs/Timetable.jsx';
import Resources from '../components/tabs/Resources.jsx';
import Mentor from '../components/tabs/Mentor.jsx';

const STEPS = [
  ['ensure_knowledge', 'Loading the knowledge base'],
  ['resolve_target', 'Matching the company and role'],
  ['web_ingest', 'Learning this company from the web'],
  ['requirements', 'Collecting the required skills'],
  ['gap_analysis', 'Comparing them with your resume'],
  ['roadmap', 'Ordering what to learn'],
  ['schedule', 'Fitting it into your timetable'],
  ['mentor', 'Writing mentor advice with the local model (slowest step)'],
  ['assemble', 'Putting it together'],
];

const TABS = [
  ['overview', 'Overview'], ['gap', 'Skill gap'], ['roadmap', 'Roadmap'], ['timetable', 'Timetable'], ['resources', 'Resources'], ['mentor', 'AI mentor'],
];

export default function Analysis() {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const tab = TABS.some(([k]) => k === params.get('tab')) ? params.get('tab') : 'overview';
  const [a, setA] = useState(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try { setA((await api(`/analyses/${id}`)).analysis); } catch (e) { setError(e.message); }
  }, [id]);
  useEffect(() => { setA(null); load(); }, [load]);
  useInterval(load, 2000, a?.status === 'processing');

  if (error) return <div className="max-w-xl"><ErrorNote>{error}</ErrorNote><p className="mt-4"><Link to="/plans">Back to your plans</Link></p></div>;
  if (!a) return <Spinner className="h-6 w-6 text-ink-3" />;

  if (a.status === 'processing') return <Processing a={a} />;
  if (a.status === 'failed') {
    return (
      <div className="max-w-xl">
        <h1 className="mb-4">The analysis did not finish</h1>
        <ErrorNote>{a.error || 'Unknown error'}</ErrorNote>
        <p className="mt-4 text-ink-2">Check that Ollama is running and both models are installed, then <Link to="/">try again</Link>.</p>
      </div>
    );
  }

  const r = a.result;
  const setTab = (k) => setParams(k === 'overview' ? {} : { tab: k }, { replace: true });
  return (
    <div>
      <header className="mb-6">
        <p className="text-sm text-ink-3"><Link to="/plans" className="text-ink-3">My plans</Link> / {a.resumeName}</p>
        <h1 className="mt-1">{r.target.company === 'Generic' ? r.target.title : `${r.target.company} ${r.target.title}`}</h1>
      </header>
      <div role="tablist" aria-label="Plan sections" className="-mx-4 mb-8 flex gap-1 overflow-x-auto border-b border-chalk-3 px-4 sm:mx-0 sm:px-0">
        {TABS.map(([k, label]) => (
          <button key={k} role="tab" id={`tab-${k}`} aria-selected={tab === k} aria-controls="panel" onClick={() => setTab(k)}
            className={`-mb-px shrink-0 border-b-2 px-4 py-2.5 text-sm font-semibold ${tab === k ? 'border-ink text-ink' : 'border-transparent text-ink-3 hover:text-ink'}`}>
            {label}
          </button>
        ))}
      </div>
      <div id="panel" role="tabpanel" aria-labelledby={`tab-${tab}`}>
        {tab === 'overview' && <Overview a={a} go={setTab} />}
        {tab === 'gap' && <GapTab a={a} />}
        {tab === 'roadmap' && <RoadmapTab a={a} />}
        {tab === 'timetable' && <Timetable a={a} onProgress={(progress) => setA((cur) => ({ ...cur, progress }))} />}
        {tab === 'resources' && <Resources a={a} />}
        {tab === 'mentor' && <Mentor a={a} onChat={(chat) => setA((cur) => ({ ...cur, chat }))} />}
      </div>
    </div>
  );
}

function Processing({ a }) {
  const done = new Set(a.steps || []);
  const current = STEPS.find(([k]) => !done.has(k) && !(k === 'web_ingest' && !done.has('web_ingest') && done.has('requirements')))?.[0];
  return (
    <div className="max-w-xl">
      <h1 className="mb-2">Building your plan</h1>
      <p className="mb-8 text-ink-2">The local model is working through your resume and the role requirements. With a small model this usually takes one to three minutes. You can leave this page open or come back later.</p>
      <ol className="space-y-3" aria-live="polite">
        {STEPS.filter(([k]) => k !== 'web_ingest' || done.has('web_ingest') || current === 'web_ingest').map(([k, label]) => {
          const isDone = done.has(k) || (STEPS.findIndex(([x]) => x === k) < STEPS.findIndex(([x]) => x === current));
          return (
            <li key={k} className={`flex items-center gap-3 ${isDone ? 'text-ink' : k === current ? 'font-semibold text-ink' : 'text-ink-3'}`}>
              <span className="grid h-5 w-5 place-items-center">
                {isDone ? <svg viewBox="0 0 20 20" className="h-5 w-5 text-sound" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M4 10.5l4 4 8-9" /></svg>
                  : k === current ? <Spinner className="h-4 w-4 text-span" /> : <span className="h-1.5 w-1.5 rounded-full bg-chalk-3" />}
              </span>
              {label}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
