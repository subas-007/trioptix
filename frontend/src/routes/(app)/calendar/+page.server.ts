/** R2-6: a month of ETAs, due dates and expiry dates, of what the user may view. */
import { m } from '#lib/paraglide/messages.js';
import { api, readJson } from '#lib/server/backend.ts';
import { isoDay, monthGrid } from '#lib/utils/calendar.ts';
import type { PageServerLoad } from './$types';

export interface CalendarEvent {
	model: string;
	id: string;
	name: string;
	field: 'eta' | 'due_date' | 'expiry_date';
	date: string;
	status: string;
	overdue: boolean;
}

export const load: PageServerLoad = async (event) => {
	const asked = event.url.searchParams.get('month') ?? '';
	const today = new Date();
	const match = /^(\d{4})-(\d{2})$/.exec(asked);
	let year = match ? Number(match[1]) : today.getUTCFullYear();
	let month = match ? Number(match[2]) : today.getUTCMonth() + 1;
	if (month < 1 || month > 12 || year < 1900 || year > 2999) {
		year = today.getUTCFullYear();
		month = today.getUTCMonth() + 1;
	}
	const days = monthGrid(year, month);
	const res = await api(event, `/calendar/?start=${days[0]}&end=${days[days.length - 1]}`);
	const shift = (n: number) => {
		const d = new Date(Date.UTC(year, month - 1 + n, 1));
		return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`;
	};
	return {
		title: m.nav_calendar(),
		crumbs: [{ label: m.nav_calendar() }],
		year,
		month,
		days,
		today: isoDay(today),
		prev: shift(-1),
		next: shift(1),
		events: res.ok ? ((await readJson<CalendarEvent[]>(res)) ?? []) : [],
		loadError: res.ok ? null : m.load_failed()
	};
};
