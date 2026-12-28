import { useEffect, useRef, useState } from 'react';
import { api } from '../../lib/api.js';
import { ErrorNote, Spinner } from '../ui.jsx';

const LISTS = [
  ['strengths', 'What is working'], ['improvement_scopes', 'Where to improve'], ['interview_tips', 'Interview tips'],
  ['project_ideas', 'Project ideas'], ['resume_tips', 'Resume tips'],
];

export default function Mentor({ a, onChat }) {
  const m = a.result.mentor;
  const role = a.result.target.title;
  const suggestions = [
    `What should I focus on this week for ${role}?`,
    `How is the ${a.company === 'Generic' ? '' : a.company + ' '}${role} interview structured?`,
    'Suggest a project that would close my biggest gap.',
    'How can I improve my resume for this role?',
  ];
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const end = useRef(null);
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }); }, [a.chat.length, busy]);

  async function send(text) {
    const question = (text ?? q).trim();
    if (question.length < 2 || busy) return;
    setError(''); setBusy(true); setQ('');
    onChat([...a.chat, { role: 'user', content: question }]);
    try {
      const out = await api(`/analyses/${a.id}/chat`, { method: 'POST', body: { question } });
      onChat([...a.chat, { role: 'user', content: question }, { role: 'assistant', content: out.answer, sources: out.sources }]);
    } catch (e) { setError(e.message); onChat(a.chat); setQ(question); } finally { setBusy(false); }
  }

  return (
    <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <div className="space-y-8">
        <p className="text-xs text-ink-3">{m.generated_by === 'llm+rag' ? 'Written by your local model from retrieved knowledge and your resume.' : 'The local model returned nothing usable, so this advice comes from curated notes. Retry later for personalised wording.'}</p>
        <section>
          <h2 className="mb-3">Next two weeks</h2>
          <ol className="list-decimal space-y-2 pl-5">{m.priorities.map((t, i) => <li key={i}>{t}</li>)}</ol>
        </section>
        {LISTS.map(([k, title]) => m[k]?.length > 0 && (
          <section key={k}><h2 className="mb-3 text-xl">{title}</h2><ul className="list-disc space-y-1.5 pl-5 text-ink-2">{m[k].map((t, i) => <li key={i}>{t}</li>)}</ul></section>
        ))}
        {m.sources?.length > 0 && (
          <details className="text-sm text-ink-2">
            <summary className="cursor-pointer font-semibold">Knowledge used ({m.sources.length} passages)</summary>
            <ul className="mt-3 space-y-3">{m.sources.map((s) => <Source key={s.id} s={s} />)}</ul>
          </details>
        )}
      </div>

      <section className="flex min-h-[28rem] flex-col lg:sticky lg:top-6 lg:max-h-[calc(100vh-3rem)] lg:self-start" aria-label="Ask the mentor">
        <h2 className="mb-3">Ask the mentor</h2>
        <div className="flex-1 space-y-5 overflow-y-auto border-y border-chalk-3 py-4" aria-live="polite">
          {a.chat.length === 0 && (
            <div>
              <p className="mb-3 text-ink-2">Ask anything about this role. Answers come from the knowledge base and your resume, with sources.</p>
              <div className="flex flex-col items-start gap-2">{suggestions.map((s) => <button key={s} className="rounded-md border border-chalk-3 bg-white px-3 py-2 text-left text-sm hover:bg-chalk-2" onClick={() => send(s)}>{s}</button>)}</div>
            </div>
          )}
          {a.chat.map((c, i) => (
            <div key={i} className={c.role === 'user' ? 'ml-8 rounded-lg bg-ink px-4 py-2.5 text-chalk' : ''}>
              <p className="whitespace-pre-wrap">{c.content}</p>
              {c.sources?.length > 0 && (
                <details className="mt-2 text-sm text-ink-2"><summary className="cursor-pointer font-semibold">Sources ({c.sources.length})</summary><ul className="mt-2 space-y-2">{c.sources.map((s) => <Source key={s.id} s={s} />)}</ul></details>
              )}
            </div>
          ))}
          {busy && <p className="flex items-center gap-2 text-ink-3"><Spinner />Searching and thinking…</p>}
          <div ref={end} />
        </div>
        <ErrorNote className="mt-3">{error}</ErrorNote>
        <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <label htmlFor="ask" className="sr-only">Your question</label>
          <input id="ask" className="input" value={q} onChange={(e) => setQ(e.target.value)} maxLength={800} placeholder="Ask about skills, interviews, projects…" disabled={busy} />
          <button className="btn-primary" disabled={busy || q.trim().length < 2}>Ask</button>
        </form>
        {a.chat.length > 0 && <button className="btn-quiet mt-2 self-start" onClick={async () => { await api(`/analyses/${a.id}/chat`, { method: 'DELETE' }); onChat([]); }}>Clear conversation</button>}
      </section>
    </div>
  );
}

function Source({ s }) {
  return (
    <li className="border-l-2 border-chalk-3 pl-3">
      <span className="font-semibold text-ink">{s.type || 'note'}{s.source === 'web' ? ' (from the web)' : ''}</span>
      <p className="text-ink-2">{s.text}{s.text?.length >= 400 ? '…' : ''}</p>
      {s.url && <a href={s.url} target="_blank" rel="noreferrer noopener">{s.url}</a>}
    </li>
  );
}
