/** Release 2, request 7: the executive charts' options, built from the API and the chart tokens. */
import { describe, expect, it } from 'vitest';
import {
	DEFAULT_RANGE,
	agingOption,
	isEmpty,
	parseRange,
	patchOption,
	tierOption,
	trendOption,
	type ChartTokens
} from '../src/lib/utils/executive.ts';

const T: ChartTokens = {
	font: 'Inter',
	text: '#111',
	muted: '#666',
	grid: '#ddd',
	surface: '#fff',
	series1: 'blue',
	series2: 'orange',
	riskHigh: 'red',
	sev: { critical: 'c', high: 'h', medium: 'm', low: 'l' },
	success: 'green',
	warning: 'amber',
	neutral: 'grey',
	context: 'slate',
	faint: 'pale',
	shadow: 'none',
	animate: false
};
type Series = { name: string; data: unknown[]; itemStyle: { color: string; borderRadius?: unknown } };
const series = (o: { series?: unknown }) => o.series as Series[];

describe('executive charts', () => {
	it('accepts only the offered ranges', () => {
		expect(parseRange('365')).toBe(365);
		expect(parseRange('45')).toBe(DEFAULT_RANGE);
		expect(parseRange(null)).toBe(DEFAULT_RANGE);
	});

	it('stacks the trend from above tolerance (in the risk colour, from zero), then other rated, then not rated', () => {
		const points = [
			{ date: '2026-12-22', scenarios: 8, rated: 6, high: 4 },
			{ date: '2026-12-23', scenarios: 8, rated: 8, high: 3 }
		];
		const s = series(trendOption(points, { high: 'High', other: 'Other', unrated: 'Unrated' }, T));
		// The first series of a stack starts at zero, so the red line is the count above tolerance.
		expect(s.map((x) => x.name)).toEqual(['High', 'Other', 'Unrated']);
		expect(s.map((x) => x.data)).toEqual([
			[
				['2026-12-22', 4],
				['2026-12-23', 3]
			],
			[
				['2026-12-22', 2],
				['2026-12-23', 5]
			],
			[
				['2026-12-22', 2],
				['2026-12-23', 0]
			]
		]);
		expect(s.map((x) => x.itemStyle.color)).toEqual(['red', 'slate', 'pale']);
	});

	it('stacks aging worst first, in the severity ramp, rounding only the top', () => {
		const bands: { band: '0_30' | 'over_90'; by_severity: Record<string, number> }[] = [
			{ band: '0_30', by_severity: { '3': 1, '0': 2 } },
			{ band: 'over_90', by_severity: { '2': 3 } }
		];
		const s = series(
			agingOption(
				bands,
				(b) => b,
				(v) => v,
				T
			)
		);
		expect(s.map((x) => x.itemStyle.color)).toEqual(['c', 'h', 'm', 'l']);
		expect(s.map((x) => x.data)).toEqual([
			[1, 0],
			[0, 3],
			[0, 0],
			[2, 0]
		]);
		expect(s.map((x) => x.itemStyle.borderRadius)).toEqual([0, 0, 0, [4, 4, 0, 0]]);
	});

	it('draws patch states in status colours and leaves out empty slices', () => {
		const o = patchOption(
			{ total: 5, deployed: 3, overdue: 0, pending: 2, compliance: 60 },
			{ deployed: 'D', overdue: 'O', pending: 'P', compliance: 'C' },
			'60%',
			T
		);
		const data = (o.series as { data: { name: string; itemStyle: { color: string } }[] }[])[0]!.data;
		expect(data.map((d) => [d.name, d.itemStyle.color])).toEqual([
			['D', 'green'],
			['P', 'grey']
		]);
		expect((o.title as { text: string }).text).toBe('60%');
	});

	it('orders tiers most critical first, in one context grey', () => {
		const s = series(tierOption({ critical: 1, high: 2, medium: 0, low: 4 }, (t) => t, 'Vendors', T));
		expect(s[0]!.data).toEqual([1, 2, 0, 4]);
		expect(s[0]!.itemStyle.color).toBe('slate');
	});

	it('knows when there is nothing to draw', () => {
		expect(isEmpty(null)).toBe(true);
		expect(isEmpty({ days: 90, points: [{ date: 'x', scenarios: 0, rated: 0, high: 0 }] })).toBe(true);
		expect(isEmpty({ by_tier: { critical: 0, high: 0, medium: 0, low: 0 }, total: 0 })).toBe(true);
		expect(isEmpty({ total: 2, deployed: 1, overdue: 0, pending: 1, compliance: 50 })).toBe(false);
	});
});
