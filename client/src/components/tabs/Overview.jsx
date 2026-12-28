import Span from '../Span.jsx';
import { Meter, Notice } from '../ui.jsx';
import { STATUS } from '../../lib/format.js';

export default function Overview({ a, go }) {
  const { gap, mentor, target, schedule } = a.result;
  const p = a.progress;
  return (
    <div className="space-y-12">
      <section>
        <div className="mb-6 flex flex-wrap items-end gap-x-8 gap-y-2">
          <div>
            <p className="tnum text-6xl font-bold leading-none tracking-tightest">{gap.score}<span className="text-3xl text-ink-3">%</span></p>
            <p className="mt-1 text-sm text-ink-3">weighted match with the role</p>
          </div>
          <div className="min-w-0 basis-full sm:basis-0 sm:flex-1">
            <h2 className="mb-1">{gap.verdict}</h2>
            <p className="max-w-2xl text-ink-2">{mentor.headline}</p>
          </div>
        </div>
        <Span items={gap.items} from="Your resume" to={target.company === 'Generic' ? target.title : target.company} />
        <p className="mt-5 text-sm text-ink-2">
          {gap.counts.strong} met · {gap.counts.partial} partly there · {gap.counts.missing} missing. Must-haves covered: {gap.must_have.met} of {gap.must_have.total}.{' '}
          <button className="font-semibold text-span-dark underline underline-offset-2" onClick={() => go('gap')}>See every skill</button>
        </p>
      </section>

      {a.result.warnings?.length > 0 && <div className="space-y-2">{a.result.warnings.map((w, i) => <Notice key={i} tone="warn">{w}</Notice>)}</div>}

      <div className="grid gap-12 lg:grid-cols-2">
        <section>
          <h2 className="mb-4">Do these first</h2>
          <ol className="space-y-3">
            {mentor.priorities.slice(0, 5).map((t, i) => (
              <li key={i} className="flex gap-3"><span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-ink text-xs font-bold text-chalk">{i + 1}</span><span>{t}</span></li>
            ))}
          </ol>
          <button className="btn-quiet mt-5" onClick={() => go('mentor')}>More mentor advice</button>
        </section>

        <section>
          <h2 className="mb-4">Your progress</h2>
          {p ? (
            <>
              <div className="mb-2 flex items-baseline justify-between"><span className="font-semibold">{p.hoursDone}h of {p.hoursTotal}h planned</span><span className="text-ink-3">{p.percent}%</span></div>
              <Meter value={p.percent} />
              <dl className="mt-5 grid grid-cols-3 gap-4 text-sm">
                <div><dt className="text-ink-3">Day streak</dt><dd className="text-2xl font-bold">{p.streak}</dd></div>
                <div><dt className="text-ink-3">Match now</dt><dd className="text-2xl font-bold">{p.readiness.baseline}%</dd></div>
                <div><dt className="text-ink-3">If you finish</dt><dd className="text-2xl font-bold text-span-dark">{p.readiness.projected}%</dd></div>
              </dl>
              {schedule.fits === false && <p className="mt-4 text-sm text-ink-2">Your timetable covers {schedule.coverage_percent}% of the plan. Increase hours or weeks to cover the rest.</p>}
              <button className="btn-primary mt-5" onClick={() => go('timetable')}>Open timetable</button>
            </>
          ) : null}
        </section>
      </div>

      <section>
        <h2 className="mb-4">By area</h2>
        <ul className="grid gap-x-10 gap-y-3 sm:grid-cols-2">
          {gap.categories.map((c) => (
            <li key={c.category}>
              <div className="mb-1 flex justify-between text-sm"><span className="font-semibold">{c.category}</span><span className="text-ink-3">{c.score}%</span></div>
              <Meter value={c.score} color={c.score >= 70 ? STATUS.strong.fill : c.score >= 35 ? STATUS.partial.fill : STATUS.missing.fill} />
            </li>
          ))}
        </ul>
      </section>

      <section className="max-w-3xl">
        <h2 className="mb-2">About this role</h2>
        <p className="text-ink-2">{target.summary}</p>
        {target.web_sources?.length > 0 && (
          <p className="mt-3 text-sm text-ink-3">Learned from the web: {target.web_sources.map((s, i) => <span key={s.url}>{i > 0 && ', '}<a href={s.url} target="_blank" rel="noreferrer noopener">{s.title || s.url}</a></span>)}</p>
        )}
      </section>
    </div>
  );
}
