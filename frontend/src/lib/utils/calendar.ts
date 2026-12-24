/** R2-6 calendar helpers. */
export const isoDay = (d: Date) => d.toISOString().slice(0, 10);

/** The weeks (Monday first) that hold the month, as UTC dates. */
export function monthGrid(year: number, month: number): string[] {
	const first = new Date(Date.UTC(year, month - 1, 1));
	const start = new Date(first);
	start.setUTCDate(1 - ((first.getUTCDay() + 6) % 7));
	const last = new Date(Date.UTC(year, month, 0));
	const end = new Date(last);
	end.setUTCDate(last.getUTCDate() + (6 - ((last.getUTCDay() + 6) % 7)));
	const days: string[] = [];
	for (const d = new Date(start); d <= end; d.setUTCDate(d.getUTCDate() + 1)) days.push(isoDay(d));
	return days;
}
