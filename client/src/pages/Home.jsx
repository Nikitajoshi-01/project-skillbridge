import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../lib/api.js';
import { useAuth } from '../lib/auth.jsx';
import { ErrorNote, Field, Notice, Spinner, useAsync, useInterval } from '../components/ui.jsx';
import { fmtDate } from '../lib/format.js';

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const STEP_LABEL = { parse: 'Reading the file', chunk_and_index: 'Splitting and indexing', retrieve_sections: 'Retrieving key sections', extract: 'Extracting skills with the local model', ground_and_score: 'Verifying against your text' };

export default function Home() {
  const { user } = useAuth();
  const nav = useNavigate();
  const catalog = useAsync(() => api('/catalog'), []);
  const [resumes, setResumes] = useState([]);
  const [resumeId, setResumeId] = useState('');
  const [uploading, setUploading] = useState(false);
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState('');
  const [company, setCompany] = useState('Amazon');
  const [role, setRole] = useState('SDE Intern');
  const [hours, setHours] = useState(user?.preferences?.hoursPerWeek || 10);
  const [weeks, setWeeks] = useState(user?.preferences?.weeks || 8);
  const [start, setStart] = useState(new Date().toLocaleDateString('en-CA'));
  const [days, setDays] = useState([0, 1, 2, 3, 4, 5]);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);

  const loadResumes = useCallback(async () => {
    try {
      const { resumes: list } = await api('/resumes');
      setResumes(list);
      setResumeId((cur) => cur || list.find((r) => r.status === 'ready')?.id || '');
    } catch (e) { setError(e.message); }
  }, []);
  useEffect(() => { loadResumes(); }, [loadResumes]);
  const processing = resumes.some((r) => r.status === 'processing');
  useInterval(loadResumes, 1500, processing);

  const roles = catalog.data?.roles || [];
  const companies = catalog.data?.companies || [];
  const selected = resumes.find((r) => r.id === resumeId);
  const known = useMemo(() => companies.find((c) => c.name.toLowerCase() === company.trim().toLowerCase()), [companies, company]);

  async function upload(file) {
    if (!file) return;
    setError(''); setUploading(true);
    try {
      const form = new FormData(); form.append('file', file);
      const { resume } = await api('/resumes', { method: 'POST', form });
      setResumeId(resume.id);
      await loadResumes();
    } catch (e) { setError(e.message); } finally { setUploading(false); if (fileRef.current) fileRef.current.value = ''; }
  }

  async function analyze(e) {
    e.preventDefault();
    setError(''); setBusy(true);
    try {
      const { analysis } = await api('/analyses', { method: 'POST', body: { resumeId, company: company.trim() || 'Generic', role, hoursPerWeek: Number(hours), weeks: Number(weeks), startDate: start, studyDays: days } });
      nav(`/analysis/${analysis.id}`);
    } catch (err) { setError(err.message); setBusy(false); }
  }

  const toggleDay = (d) => setDays((cur) => (cur.includes(d) ? cur.filter((x) => x !== d) : [...cur, d].sort()));
  const ready = selected?.status === 'ready';

  return (
    <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_320px]">
      <form onSubmit={analyze} className="min-w-0 space-y-10">
        <header>
          <h1 className="mb-2">Hi {user?.name?.split(' ')[0]}, what role are you aiming for?</h1>
          <p className="max-w-xl text-ink-2">Add your resume, choose a target, and SkillBridge will compare your skills with what the role asks for, then build a study timetable.</p>
        </header>

        <section aria-labelledby="s-resume">
          <h2 id="s-resume" className="mb-1">Your resume</h2>
          <p className="hint mb-4">PDF, DOCX or TXT, up to 8 MB. It is analysed by the model running on your computer.</p>
          <div
            onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files?.[0]); }}
            className={`flex flex-col items-start gap-3 rounded-lg border-2 border-dashed p-5 transition-colors sm:flex-row sm:items-center ${drag ? 'border-span bg-span-soft' : 'border-chalk-3 bg-white/60'}`}
          >
            <input ref={fileRef} id="resume-file" type="file" accept=".pdf,.docx,.txt,.md" className="sr-only" onChange={(e) => upload(e.target.files?.[0])} />
            <label htmlFor="resume-file" className="btn-ghost cursor-pointer">{uploading ? <Spinner /> : null}Choose a file</label>
            <span className="text-sm text-ink-2">or drop it here</span>
          </div>

          {resumes.length > 0 && (
            <ul className="mt-4 divide-y divide-chalk-3 rounded-lg border border-chalk-3 bg-white/60">
              {resumes.slice(0, 4).map((r) => (
                <li key={r.id} className="flex items-center gap-3 px-4 py-3">
                  <input type="radio" name="resume" id={`r-${r.id}`} checked={resumeId === r.id} disabled={r.status !== 'ready'} onChange={() => setResumeId(r.id)} className="h-4 w-4 accent-[#0F7A82]" />
                  <label htmlFor={`r-${r.id}`} className="min-w-0 flex-1">
                    <span className="block truncate font-semibold">{r.originalName}</span>
                    <span className="block text-sm text-ink-3">
                      {r.status === 'processing' && <><Spinner className="mr-1 inline h-3 w-3" />{STEP_LABEL[(r.steps || []).at(-1)] ? `${STEP_LABEL[r.steps.at(-1)]} done, continuing` : 'Starting'}</>}
                      {r.status === 'ready' && `${r.profile?.skills?.length ?? 0} skills found · added ${fmtDate(r.createdAt, { day: 'numeric', month: 'short' })}`}
                      {r.status === 'failed' && <span className="text-fault">{r.error || 'Processing failed'}</span>}
                    </span>
                  </label>
                  <button type="button" className="btn-quiet" aria-label={`Remove ${r.originalName}`} onClick={async () => { await api(`/resumes/${r.id}`, { method: 'DELETE' }); if (resumeId === r.id) setResumeId(''); loadResumes(); }}>Remove</button>
                </li>
              ))}
            </ul>
          )}
          {ready && selected.profile?.skills?.length > 0 && (
            <p className="mt-3 max-w-2xl text-sm text-ink-2">
              <span className="font-semibold text-ink">Detected: </span>
              {selected.profile.skills.slice(0, 14).map((s) => s.name).join(', ')}{selected.profile.skills.length > 14 ? ` and ${selected.profile.skills.length - 14} more` : ''}
            </p>
          )}
        </section>

        <section aria-labelledby="s-target">
          <h2 id="s-target" className="mb-1">Target</h2>
          <p className="hint mb-4">Pick a role and a company. Company expectations stack on top of the generic role.</p>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Company" htmlFor="company">
              <input id="company" className="input" list="companies" value={company} onChange={(e) => setCompany(e.target.value)} placeholder="Amazon, Google, or any company" autoComplete="off" />
              <datalist id="companies">{companies.map((c) => <option key={c.id} value={c.name} />)}<option value="Generic" /></datalist>
            </Field>
            <Field label="Role" htmlFor="role">
              <select id="role" className="input" value={role} onChange={(e) => setRole(e.target.value)}>
                {roles.map((r) => <option key={r.id} value={r.title}>{r.title}</option>)}
              </select>
            </Field>
          </div>
          <div className="mt-3 max-w-2xl">
            {company.trim() && company.trim().toLowerCase() !== 'generic' && !known && (
              <Notice tone="warn">“{company}” is not in the curated list. SkillBridge will try to learn its requirements from the web (needs internet for that step) and fall back to the generic {role} profile if it cannot.</Notice>
            )}
            {known && !known.roles.includes(roles.find((r) => r.title === role)?.id) && <p className="hint">No {known.name}-specific notes for this role yet. The generic {role} profile will be used.</p>}
          </div>
        </section>

        <section aria-labelledby="s-plan">
          <h2 id="s-plan" className="mb-1">Study plan</h2>
          <p className="hint mb-4">The timetable fits your available time. If it cannot cover everything, you will see what is left over.</p>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Hours per week" htmlFor="hours"><input id="hours" type="number" min="1" max="60" step="0.5" className="input" value={hours} onChange={(e) => setHours(e.target.value)} /></Field>
            <Field label="Weeks available" htmlFor="weeks"><input id="weeks" type="number" min="1" max="52" className="input" value={weeks} onChange={(e) => setWeeks(e.target.value)} /></Field>
            <Field label="Start date" htmlFor="start"><input id="start" type="date" className="input" value={start} onChange={(e) => setStart(e.target.value)} /></Field>
          </div>
          <fieldset className="mt-4">
            <legend className="label">Days you can study</legend>
            <div className="flex flex-wrap gap-2">
              {DAYS.map((d, i) => (
                <label key={d} className={`cursor-pointer select-none rounded-md border px-3.5 py-2 text-sm font-semibold ${days.includes(i) ? 'border-ink bg-ink text-chalk' : 'border-chalk-3 bg-white text-ink-2 hover:bg-chalk-2'}`}>
                  <input type="checkbox" className="sr-only" checked={days.includes(i)} onChange={() => toggleDay(i)} />{d}
                </label>
              ))}
            </div>
          </fieldset>
        </section>

        <div>
          <ErrorNote className="mb-4 max-w-xl">{error}</ErrorNote>
          <button className="btn-primary px-6 py-3 text-base" disabled={busy || !ready || days.length === 0 || !role}>
            {busy && <Spinner />}Analyze my gap
          </button>
          {!ready && <p className="hint mt-2">{processing ? 'Waiting for your resume to finish processing.' : 'Add a resume to continue.'}</p>}
        </div>
      </form>

      <aside className="lg:border-l lg:border-chalk-3 lg:pl-8" aria-label="Recent plans"><Recent /></aside>
    </div>
  );
}

function Recent() {
  const { data, loading } = useAsync(() => api('/analyses'), []);
  const list = data?.analyses || [];
  return (
    <>
      <h2 className="mb-3 text-lg">Recent plans</h2>
      {loading && <Spinner className="h-5 w-5 text-ink-3" />}
      {!loading && list.length === 0 && <p className="text-sm text-ink-3">Your finished analyses will show up here.</p>}
      <ul className="space-y-1">
        {list.slice(0, 6).map((a) => (
          <li key={a.id}>
            <Link to={`/analysis/${a.id}`} className="-mx-2 block rounded-md px-2 py-2 text-ink no-underline hover:bg-chalk-2">
              <span className="block font-semibold">{a.company === 'Generic' ? a.role : `${a.company} ${a.role}`}</span>
              <span className="block text-sm text-ink-3">
                {a.status === 'ready' ? `${a.score}% match · ${a.progress}% done` : a.status === 'processing' ? 'Analyzing…' : 'Failed'}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {list.length > 6 && <Link to="/plans" className="text-sm font-semibold">See all plans</Link>}
    </>
  );
}
