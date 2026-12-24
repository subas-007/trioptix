import { describe, expect, it } from 'vitest';
import { pointLabel } from '#lib/utils/bia.ts';

describe('pointLabel', () => {
	it('uses the shortest exact unit, as the API report does', () => {
		const h = 3600;
		expect([h, 4 * h, 24 * h, 72 * h, 168 * h, 720 * h, 14 * 24 * h].map(pointLabel)).toEqual([
			'1 h',
			'4 h',
			'1 day',
			'3 days',
			'1 week',
			'30 days',
			'2 weeks'
		]);
		expect(pointLabel(1800)).toBe('30 min');
	});
});
