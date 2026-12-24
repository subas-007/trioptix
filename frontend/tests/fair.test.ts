/** Release 3: the FAIR form, its payload, error labels, money and the loss exceedance chart. */
import { describe, expect, it } from 'vitest';
import type { ChartTokens } from '../src/lib/utils/executive.ts';
import {
	chanceAt,
	exceedanceOption,
	exceedanceRows,
	fairPayload,
	fairSchema,
	fairValues,
	formatMoney,
	rangeIssues,
	readableError,
	type FairAnalysis
} from '../src/lib/utils/fair.ts';

const T = {
	font: 'Inter',
	text: '#111',
	muted: '#666',
	grid: '#ddd',
	surface: '#fff',
	series1: 'blue',
	series2: 'orange',
	animate: false,
	shadow: 'none'
} as ChartTokens;

const results = (mean: number, curve: [number, number][]) => ({
	mean,
	p10: 0,
	p50: mean,
	p90: mean * 2,
	p95: mean * 3,
	p99: mean * 4,
	max: mean * 5,
	loss_year_probability: 0.4,
	lef_mean: 0.5,
	loss_per_event_mean: mean * 2,
	exceedance: curve
});
const curve = (top: number): [number, number][] =>
	Array.from({ length: 26 }, (_, i) => [(top * i) / 25, Math.max(0, 0.5 - i / 50)]);
const ANALYSIS: FairAnalysis = {
	currency: '€',
	iterations: 10000,
	current: {
		inputs: {
			tef: { min: 1, likely: 2, max: 4 },
			vulnerability: { min: 10, likely: 20, max: 30 },
			primary_loss: { min: 1000, likely: 5000, max: 20000 },
			secondary_probability: { min: 5, likely: 10, max: 20 },
			secondary_loss: { min: 10000, likely: 50000, max: 100000 }
		},
		results: results(4000, curve(50000))
	},
	residual: {
		inputs: { lef: { min: 0.1, likely: 0.2, max: 0.5 }, primary_loss: { min: 1, likely: 2, max: 3 } },
		results: results(1000, curve(20000))
	}
};

describe('FAIR form', () => {
	it('round-trips saved inputs into the form and back', () => {
		const values = fairValues(ANALYSIS);
		expect(values.current.mode).toBe('tef');
		expect(values.current.secondary).toBe(true);
		expect(values.residual.mode).toBe('lef');
		expect(values.with_residual).toBe(true);
		expect(fairPayload(values)).toEqual({
			current: ANALYSIS.current.inputs,
			residual: ANALYSIS.residual!.inputs
		});
	});

	it('sends only the ranges the chosen mode uses, and no residual unless asked', () => {
		const values = fairValues(ANALYSIS);
		values.current.mode = 'lef';
		values.current.lef = { min: '0.5', likely: '1', max: '2' };
		values.current.secondary = false;
		values.with_residual = false;
		expect(fairPayload(values)).toEqual({
			current: { lef: { min: 0.5, likely: 1, max: 2 }, primary_loss: ANALYSIS.current.inputs.primary_loss }
		});
	});

	it('starts empty without an analysis', () => {
		const values = fairValues(null);
		expect(values.current.mode).toBe('lef');
		expect(values.current.lef).toEqual({ min: '', likely: '', max: '' });
		expect(values.with_residual).toBe(false);
	});

	it('checks each range: filled, numeric, ordered, within the limit', () => {
		expect(rangeIssues({ min: '1', likely: '2', max: '3' }, 100)).toEqual([]);
		expect(rangeIssues({ min: '', likely: '2', max: '3' }, 100)).toHaveLength(1);
		expect(rangeIssues({ min: '-1', likely: '2', max: '3' }, 100)).toHaveLength(1);
		expect(rangeIssues({ min: '3', likely: '2', max: '3' }, 100)).toHaveLength(1);
		expect(rangeIssues({ min: '1', likely: '2', max: '101' }, 100)).toHaveLength(1);
	});

	it('validates only the stages and ranges that are sent', () => {
		const values = fairValues(null);
		expect(fairSchema.safeParse(values).success).toBe(false);
		values.current.lef = { min: '0.1', likely: '0.5', max: '1' };
		values.current.primary_loss = { min: '100', likely: '200', max: '300' };
		// the empty residual and secondary boxes are not sent, so not checked
		expect(fairSchema.safeParse(values).success).toBe(true);
		values.with_residual = true;
		const parsed = fairSchema.safeParse(values);
		expect(parsed.success).toBe(false);
		expect(parsed.error?.issues[0]?.path).toEqual(['residual', 'lef', 'min']);
	});
});

describe('FAIR display', () => {
	it('labels API errors by stage and field', () => {
		expect(readableError('current.lef: min ≤ likely ≤ max.')).toBe(
			'Current · Loss events a year: min ≤ likely ≤ max.'
		);
		expect(readableError('residual: primary_loss is required.')).toBe('Residual: primary_loss is required.');
		expect(readableError('Something else.')).toBe('Something else.');
	});

	it('formats money with a symbol or an ISO code', () => {
		expect(formatMoney(1_250_000, '€')).toBe('€1.3M');
		expect(formatMoney(1_250_000, 'USD')).toBe('$1.3M');
		expect(formatMoney(900, '')).toBe('900');
	});

	it('interpolates a curve and is 0 past its end', () => {
		const points: [number, number][] = [
			[0, 0.5],
			[100, 0.1]
		];
		expect(chanceAt(points, 50)).toBeCloseTo(0.3);
		expect(chanceAt(points, 200)).toBe(0);
		expect(chanceAt([], 1)).toBe(0);
	});

	it('draws current solid in series-1 and residual dashed in series-2', () => {
		const option = exceedanceOption(
			ANALYSIS,
			{ current: 'Now', residual: 'After', loss: 'Loss', chance: 'Chance' },
			T
		);
		const series = option.series as {
			name: string;
			lineStyle: { color: string; type: string };
			data: number[][];
		}[];
		expect(series.map((s) => [s.name, s.lineStyle.color, s.lineStyle.type])).toEqual([
			['Now', 'blue', 'solid'],
			['After', 'orange', 'dashed']
		]);
		expect(series[0]?.data[0]).toEqual([0, 50]);
		expect((option.legend as { show: boolean }).show).toBe(true);
	});

	it('hides the legend for a single curve, and the table has residual only when given', () => {
		const single = { ...ANALYSIS, residual: undefined };
		const option = exceedanceOption(single, { current: 'Now', residual: 'After', loss: 'L', chance: 'C' }, T);
		expect((option.legend as { show: boolean }).show).toBe(false);
		expect(exceedanceRows(single).every((r) => !('residual' in r))).toBe(true);
		const rows = exceedanceRows(ANALYSIS);
		expect(rows).toHaveLength(6);
		expect(rows.at(-1)!.residual).toBe(0);
	});
});
