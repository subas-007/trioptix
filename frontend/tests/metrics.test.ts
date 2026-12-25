import { describe, expect, it } from 'vitest';
import {
	draftOf,
	formatMetric,
	isBetter,
	payloadOf,
	powerQuery,
	trendOf,
	type Metric
} from '../src/lib/utils/metrics.ts';

const METRIC: Metric = {
	id: 'm1',
	ref_id: 'MET-1',
	name: 'Active controls',
	description: '',
	folder: { id: 'd1', str: 'Corp' },
	source: 'applied-controls',
	aggregate: 'count',
	field: '',
	filters: { status: ['active', 'deprecated'], search: 'mfa' },
	target: 10,
	direction: 'higher',
	unit: '',
	on_dashboard: true,
	value: 12,
	state: 'on_target',
	history: [
		{ date: '2026-12-01', value: null },
		{ date: '2026-12-02', value: 9 },
		{ date: '2026-12-03', value: 11 }
	]
};

describe('metric helpers (R3-5)', () => {
	it('formats values with their unit', () => {
		expect(formatMetric(null)).toBe('—');
		expect(formatMetric(1234)).toBe('1,234');
		expect(formatMetric(2.3456, 'days')).toBe('2.35 days');
	});

	it('measures the trend from the first known point, for better or worse', () => {
		expect(trendOf(METRIC.history, 12)).toEqual({ delta: 3, since: '2026-12-02' });
		expect(trendOf(null, 12)).toBeNull();
		expect(trendOf([{ date: '2026-12-01', value: null }], 12)).toBeNull();
		expect(isBetter(3, 'higher')).toBe(true);
		expect(isBetter(3, 'lower')).toBe(false);
		expect(isBetter(0, 'lower')).toBeNull();
	});

	it('round-trips a metric through its draft', () => {
		const draft = draftOf(METRIC);
		expect(draft.filters).toEqual([
			{ id: 'status', values: ['active', 'deprecated'] },
			{ id: 'search', values: ['mfa'] }
		]);
		draft.filters.push({ id: '', values: ['x'] }, { id: 'priority', values: [' '] });
		draft.target = ' ';
		draft.field = 'progress_field';
		expect(payloadOf(draft)).toMatchObject({
			filters: { status: ['active', 'deprecated'], search: 'mfa' },
			target: null,
			field: ''
		});
		expect(draftOf(null, 'd2')).toMatchObject({ folder: 'd2', aggregate: 'count', on_dashboard: true });
	});

	it('writes the Power Query for a feed', () => {
		const m = powerQuery('https://grc.example', 'vendors');
		expect(m).toContain('Web.Contents("https://grc.example/api/feeds/vendors/"');
		expect(m).toContain('Authorization = "Token " & Token');
	});
});
