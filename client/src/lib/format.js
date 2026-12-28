export const STATUS = {
  strong: { label: 'Meets target', fill: '#2E8B57', soft: 'bg-sound-soft text-sound', ring: 'ring-sound' },
  partial: { label: 'Partly there', fill: '#D9A21B', soft: 'bg-load-soft text-[#7A5A06]', ring: 'ring-load' },
  missing: { label: 'Not on your resume', fill: '#C23B2A', soft: 'bg-fault-soft text-fault', ring: 'ring-fault' },
};
export const IMPORTANCE = { must: 'Must-have', should: 'Should-have', nice: 'Nice-to-have' };
export const LEVELS = ['None', 'Familiar', 'Working', 'Proficient', 'Expert'];

export const fmtDate = (iso, opts = { weekday: 'short', day: 'numeric', month: 'short' }) =>
  new Date(iso + (iso.length === 10 ? 'T00:00:00' : '')).toLocaleDateString(undefined, opts);
export const fmtHours = (h) => (Number.isInteger(h) ? `${h}h` : `${h.toFixed(1)}h`);
export const todayKey = () => new Date().toLocaleDateString('en-CA'); // yyyy-mm-dd in local time
