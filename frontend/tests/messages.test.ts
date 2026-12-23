import { describe, expect, it } from 'vitest';
import { m } from '../src/lib/paraglide/messages.js';

/** A count is never followed by the wrong number of its noun (UAT dry run: "1 matrices"). */
describe('counted messages', () => {
	it('agree with one and many', () => {
		expect(m.ra_unrated({ count: 1 })).toBe('1 scenario is not rated yet.');
		expect(m.ra_unrated({ count: 3 })).toBe('3 scenarios are not rated yet.');
		expect(m.metric_distribution({ count: 1 })).toBe('Results of 1 requirement');
		expect(m.metric_distribution({ count: 16 })).toBe('Results of 16 requirements');
		expect(m.objects_summary({ requirements: 16, controls: 10, threats: 6, matrices: 1 })).toBe(
			'Requirements 16 · Controls 10 · Threats 6 · Matrices 1'
		);
	});
});
