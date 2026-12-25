import { m } from '#lib/paraglide/messages.js';

const WEEK = 7 * 86400;
const DAY = 86400;

/** R3-3: a BIA time point, in the shortest exact unit (1 h, 3 days, 1 week, 30 days), as the API's report. */
export function pointLabel(seconds: number): string {
	if (seconds > 0 && seconds % WEEK === 0) {
		const n = seconds / WEEK;
		return n === 1 ? m.bia_week_one() : m.bia_weeks({ n });
	}
	if (seconds > 0 && seconds % DAY === 0) {
		const n = seconds / DAY;
		return n === 1 ? m.bia_day_one() : m.bia_days({ n });
	}
	if (seconds % 3600 === 0) return m.bia_hours({ n: seconds / 3600 });
	return m.bia_minutes({ n: Math.round(seconds / 60) });
}
