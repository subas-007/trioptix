import { describe, expect, it } from 'vitest';
import { monthGrid } from '../src/lib/utils/calendar.ts';

describe('calendar month grid (R2-6)', () => {
	it('covers whole weeks, Monday first', () => {
		const days = monthGrid(2027, 3); // March 2027 starts on a Monday
		expect(days[0]).toBe('2027-03-01');
		expect(days.length % 7).toBe(0);
		expect(days.at(-1)).toBe('2027-04-04');
	});

	it('starts in the previous month when the 1st is mid-week', () => {
		const days = monthGrid(2026, 12); // 1 Dec 2026 is a Tuesday
		expect(days[0]).toBe('2026-11-30');
		expect(days.at(-1)).toBe('2027-01-03');
		expect(days).toHaveLength(35);
	});

	it('handles February of a leap year', () => {
		const days = monthGrid(2028, 2);
		expect(days).toContain('2028-02-29');
		expect(days.length % 7).toBe(0);
	});
});
