import { useEffect, useState } from 'react';

export function Spinner({ className = 'h-4 w-4' }) {
  return (
    <svg className={`animate-spin ${className}`} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity=".25" strokeWidth="3" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

export function Logo({ className = '' }) {
  return (
    <span className={`inline-flex items-center gap-2 font-bold tracking-tight ${className}`}>
      <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="7" fill="#13222B" />
        <path d="M4 21h24" stroke="#F1F4F2" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M7 21c2-9 16-9 18 0" fill="none" stroke="#3FB6BF" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M11 21v-3M16 21v-5M21 21v-3" stroke="#F1F4F2" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
      SkillBridge
    </span>
  );
}

export function ErrorNote({ children, className = '' }) {
  if (!children) return null;
  return <p role="alert" className={`rounded-md border border-fault/30 bg-fault-soft px-3 py-2 text-sm text-fault ${className}`}>{children}</p>;
}

export function Notice({ tone = 'info', children, className = '' }) {
  const tones = { info: 'border-span/30 bg-span-soft text-span-dark', warn: 'border-load/40 bg-load-soft text-[#6B4F05]' };
  return <div className={`rounded-md border px-3 py-2 text-sm ${tones[tone]} ${className}`}>{children}</div>;
}

export function Field({ label, hint, children, htmlFor }) {
  return (
    <div>
      <label className="label" htmlFor={htmlFor}>{label}</label>
      {children}
      {hint && <p className="hint mt-1">{hint}</p>}
    </div>
  );
}

export function Meter({ value, className = '', color = '#0F7A82' }) {
  return (
    <div className={`h-1.5 w-full overflow-hidden rounded-full bg-chalk-3 ${className}`} role="progressbar" aria-valuenow={value} aria-valuemin={0} aria-valuemax={100}>
      <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${Math.max(0, Math.min(100, value))}%`, background: color }} />
    </div>
  );
}

export function useInterval(fn, ms, active = true) {
  useEffect(() => {
    if (!active) return undefined;
    const id = setInterval(fn, ms);
    return () => clearInterval(id);
  }, [fn, ms, active]);
}

export function useAsync(fn, deps) {
  const [state, set] = useState({ loading: true, data: null, error: null });
  useEffect(() => {
    let live = true;
    set((s) => ({ ...s, loading: true }));
    fn().then((data) => live && set({ loading: false, data, error: null })).catch((error) => live && set({ loading: false, data: null, error }));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return state;
}
