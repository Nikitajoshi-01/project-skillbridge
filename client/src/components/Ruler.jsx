import { LEVELS, STATUS } from '../lib/format.js';

/** Survey-rod style level gauge: solid = what you have, hatched = distance still to cover, tick = target. */
export default function Ruler({ have, need, status }) {
  const fill = STATUS[status]?.fill ?? '#0F7A82';
  return (
    <div className="w-full" role="img" aria-label={`You: ${LEVELS[have]}. Target: ${LEVELS[need]}.`}>
      <div className="relative h-3 overflow-hidden rounded-[3px] bg-white ring-1 ring-chalk-3">
        <div className="absolute inset-y-0 left-0" style={{ width: `${(have / 4) * 100}%`, background: fill }} />
        {need > have && <div className="hatch absolute inset-y-0" style={{ left: `${(have / 4) * 100}%`, width: `${((need - have) / 4) * 100}%` }} />}
        {[1, 2, 3].map((n) => <div key={n} className="absolute inset-y-0 w-px bg-ink/25" style={{ left: `${n * 25}%` }} />)}
      </div>
      <div className="relative mt-0.5 h-2.5">
        <span className="absolute -top-[19px] h-5 w-[3px] -translate-x-1/2 rounded bg-ink" style={{ left: `${(need / 4) * 100}%` }} title={`Target: ${LEVELS[need]}`} />
      </div>
    </div>
  );
}
