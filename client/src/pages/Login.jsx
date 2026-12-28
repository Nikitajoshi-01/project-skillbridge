import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../lib/auth.jsx';
import { ErrorNote, Field, Logo, Spinner } from '../components/ui.jsx';
import Span from '../components/Span.jsx';

// An illustrative, clearly labelled example. It is not the user's data.
const SAMPLE = [
  ['must', 'strong', 1], ['must', 'strong', 1], ['must', 'partial', 0.5], ['must', 'missing', 0], ['should', 'strong', 1], ['should', 'partial', 0.66],
  ['should', 'missing', 0], ['should', 'strong', 1], ['nice', 'partial', 0.5], ['nice', 'missing', 0], ['must', 'strong', 1], ['should', 'partial', 0.33],
].map(([importance, status, coverage], i) => ({ req_id: `s${i}`, name: 'Example skill', importance, status, coverage, have: Math.round(coverage * 3), need: 3, evidence: [] }));

export default function Login() {
  const { login, register } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [mode, setMode] = useState('login');
  const [form, setForm] = useState({ name: '', email: '', password: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function submit(e) {
    e.preventDefault();
    setError(''); setBusy(true);
    try {
      if (mode === 'login') await login(form.email, form.password);
      else await register(form.name, form.email, form.password);
      nav(loc.state?.from || '/', { replace: true });
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-[minmax(0,460px)_1fr]">
      <section className="flex flex-col justify-between px-6 py-8 sm:px-12">
        <Logo />
        <div className="py-12">
          <h1 className="mb-3 text-[2.6rem]">{mode === 'login' ? 'Welcome back' : 'Create your account'}</h1>
          <p className="mb-8 max-w-sm text-ink-2">{mode === 'login' ? 'Sign in to continue your study plan.' : 'Your resume and plans stay on your own machine.'}</p>
          <form onSubmit={submit} className="max-w-sm space-y-4" noValidate>
            {mode === 'register' && (
              <Field label="Full name" htmlFor="name"><input id="name" className="input" autoComplete="name" value={form.name} onChange={set('name')} required minLength={2} /></Field>
            )}
            <Field label="Email" htmlFor="email"><input id="email" type="email" className="input" autoComplete="email" value={form.email} onChange={set('email')} required /></Field>
            <Field label="Password" htmlFor="password" hint={mode === 'register' ? 'At least 8 characters, with a letter and a number.' : undefined}>
              <input id="password" type="password" className="input" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={form.password} onChange={set('password')} required />
            </Field>
            <ErrorNote>{error}</ErrorNote>
            <button className="btn-primary w-full" disabled={busy}>{busy && <Spinner />}{mode === 'login' ? 'Sign in' : 'Create account'}</button>
          </form>
          <p className="mt-6 text-sm text-ink-2">
            {mode === 'login' ? 'New here? ' : 'Already have an account? '}
            <button type="button" className="font-semibold text-span-dark underline underline-offset-2" onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError(''); }}>
              {mode === 'login' ? 'Create an account' : 'Sign in'}
            </button>
          </p>
        </div>
        <p className="hint">Runs locally with Ollama. No resume data leaves your computer.</p>
      </section>

      <section className="hidden items-center bg-chalk-2 px-12 lg:flex" aria-hidden="true">
        <div className="w-full max-w-3xl">
          <h2 className="mb-2 max-w-lg text-3xl">See exactly which requirements your resume does not cover yet.</h2>
          <p className="mb-10 max-w-md text-ink-2">Every plank is one requirement of the role. Gaps stay open until your plan closes them.</p>
          <Span items={SAMPLE} from="You" to="Target role" interactive={false} sample />
          <p className="hint mt-6">Illustration only. Your own bridge appears after you upload a resume.</p>
        </div>
      </section>
    </div>
  );
}
