import { useState } from 'react';
import { IMPORTANCE, LEVELS, STATUS } from '../lib/format.js';

const HEIGHT = { must: 64, should: 46, nice: 32 }; // plank height encodes how much the requirement matters

/**
 * The skill gap drawn as a bridge deck. Every plank is one requirement:
 *  - height = importance, fill = how much of the target level you already have, an open hole = nothing on your resume.
 */
export default function Span({ items, from = 'Your resume', to = 'Target role', interactive = true, sample = false }) {
  const [sel, setSel] = useState(null);
  const active = sel != null ? items[sel] : null;

  return (
    <figure className="w-full" aria-label="Skill gap bridge">
      <div className="flex items-end gap-2 sm:gap-4">
        <Pier label={from} />
        <div className="relative min-w-0 flex-1">
          <div className="flex items-end gap-[3px]" role="list">
            {items.map((it, i) => {
              const h = HEIGHT[it.importance] || 40;
              const st = STATUS[it.status];
              const pct = Math.round(it.coverage * 100);
              const label = `${it.name}: ${st.label}. ${IMPORTANCE[it.importance]}. You: ${LEVELS[it.have]}, target: ${LEVELS[it.need]}.`;
              const plank = (
                <span className="relative block w-full overflow-hidden rounded-[3px]" style={{ height: h, background: it.status === 'missing' ? 'transparent' : '#fff', outline: it.status === 'missing' ? `1.5px dashed ${st.fill}` : 'none', outlineOffset: -1.5 }}>
                  {it.status !== 'missing' && <span className="absolute inset-x-0 bottom-0" style={{ height: `${pct}%`, background: st.fill }} />}
                  {it.status === 'missing' && <span className="hatch absolute inset-0 opacity-60" />}
                </span>
              );
              return interactive ? (
                <button key={it.req_id} type="button" role="listitem" aria-label={label} title={label} onClick={() => setSel(sel === i ? null : i)}
                  className={`plank min-w-[10px] flex-1 rounded-[3px] ${sel === i ? 'ring-2 ring-ink ring-offset-2 ring-offset-chalk' : 'hover:brightness-95'}`} style={{ '--i': i }}>
                  {plank}
                </button>
              ) : (
                <div key={it.req_id} role="listitem" aria-label={label} className="plank min-w-[10px] flex-1" style={{ '--i': i }}>{plank}</div>
              );
            })}
          </div>
          <div className="mt-[3px] h-[5px] rounded-full bg-ink" />
          <div className="mt-1 flex justify-between px-2" aria-hidden="true">
            {Array.from({ length: 9 }).map((_, i) => <span key={i} className="h-2 w-px bg-ink/40" />)}
          </div>
        </div>
        <Pier label={to} align="right" />
      </div>

      {!sample && (
        <figcaption className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-1 text-sm text-ink-2">
          <Key color={STATUS.strong.fill} text="Meets target" />
          <Key color={STATUS.partial.fill} text="Partly there (fill = progress to target)" />
          <Key dashed color={STATUS.missing.fill} text="Missing" />
          <span className="text-ink-3">Taller plank = more important</span>
        </figcaption>
      )}

      {active && (
        <div className="mt-4 border-l-4 py-1 pl-4" style={{ borderColor: STATUS[active.status].fill }} aria-live="polite">
          <p className="font-bold text-ink">{active.name} <span className={`chip ml-1 ${STATUS[active.status].soft}`}>{STATUS[active.status].label}</span></p>
          <p className="text-sm text-ink-2">{IMPORTANCE[active.importance]} · you: {LEVELS[active.have]} · target: {LEVELS[active.need]}{active.origin === 'company' ? ' · raised for this company' : ''}</p>
          {active.evidence?.length > 0 && <p className="text-sm text-ink-3">From your resume: {active.evidence.join('; ')}</p>}
        </div>
      )}
    </figure>
  );
}

function Pier({ label, align = 'left' }) {
  return (
    <div className={`flex w-14 shrink-0 flex-col ${align === 'right' ? 'items-end text-right' : 'items-start'} sm:w-28`}>
      <span className="mb-1.5 text-xs font-semibold leading-tight text-ink-2">{label}</span>
      <span className="h-16 w-full rounded-t-md bg-ink sm:h-24" style={{ clipPath: align === 'right' ? 'polygon(0 0,100% 0,100% 100%,35% 100%)' : 'polygon(0 0,100% 0,65% 100%,0 100%)' }} />
    </div>
  );
}

function Key({ color, text, dashed }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="h-3 w-3 rounded-[2px]" style={dashed ? { outline: `1.5px dashed ${color}`, outlineOffset: -1.5 } : { background: color }} />
      {text}
    </span>
  );
}
