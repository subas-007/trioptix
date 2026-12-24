/**
 * FAIR analysis (release 3): the estimates form, its payload for PUT /risk-scenarios/{id}/fair/, the
 * money format and the loss exceedance chart. The API runs the simulation and stays authoritative;
 * the form checks only what a person can fix in place (min ≤ likely ≤ max, percentages, limits).
 *
 * Colour job (dataviz method): identity — current in series-1, residual in series-2. The light
 * orange is under 3:1 on the light surface, so residual is also dashed, the legend names both
 * lines and the panel has a table view (see app.css).
 */
import type { EChartsOption } from 'echarts';
import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';
import { getLocale } from '#lib/paraglide/runtime.js';
import { axisStyle, base, type ChartTokens } from './executive.ts';

/** The API's limits (core/fair.py). */
export const MAX_FREQUENCY = 1000;
export const MAX_MONEY = 1e13;
export const FAIR_STAGES = ['current', 'residual'] as const;
export type FairStage = (typeof FAIR_STAGES)[number];

export interface FairRange {
	min: number;
	likely: number;
	max: number;
}
export interface FairInputs {
	lef?: FairRange;
	tef?: FairRange;
	vulnerability?: FairRange;
	primary_loss: FairRange;
	secondary_probability?: FairRange;
	secondary_loss?: FairRange;
}
export interface FairResults {
	mean: number;
	p10: number;
	p50: number;
	p90: number;
	p95: number;
	p99: number;
	max: number;
	loss_year_probability: number;
	lef_mean: number;
	loss_per_event_mean: number;
	exceedance: [number, number][];
}
export interface FairStageResult {
	inputs: FairInputs;
	results: FairResults;
}
export interface FairAnalysis {
	currency: string;
	iterations: number;
	current: FairStageResult;
	residual?: FairStageResult;
}
export interface FairSummary {
	currency: string;
	scenarios: number;
	quantified: number;
	current_ale: number;
	residual_ale: number;
}

/** A range as typed: text, so an empty box stays empty instead of turning into 0. */
const range = z.object({ min: z.string(), likely: z.string(), max: z.string() });
const stage = z.object({
	mode: z.enum(['lef', 'tef']),
	lef: range,
	tef: range,
	vulnerability: range,
	primary_loss: range,
	secondary: z.boolean(),
	secondary_probability: range,
	secondary_loss: range
});
type StageForm = z.infer<typeof stage>;
type RangeKey = 'lef' | 'tef' | 'vulnerability' | 'primary_loss' | 'secondary_probability' | 'secondary_loss';

/** Which ranges a stage sends, with the most each may hold. */
function used(s: StageForm): [RangeKey, number][] {
	const out: [RangeKey, number][] =
		s.mode === 'lef'
			? [['lef', MAX_FREQUENCY]]
			: [
					['tef', MAX_FREQUENCY],
					['vulnerability', 100]
				];
	out.push(['primary_loss', MAX_MONEY]);
	if (s.secondary) out.push(['secondary_probability', 100], ['secondary_loss', MAX_MONEY]);
	return out;
}

const NUMBER = /^\d+(\.\d+)?$/;

/** The messages for one range, or none: every box filled, min ≤ likely ≤ max, within the limit. */
export function rangeIssues(r: { min: string; likely: string; max: string }, maximum: number): string[] {
	const raw = [r.min, r.likely, r.max].map((v) => v.trim());
	if (raw.some((v) => v === '')) return [m.fair_err_fill()];
	if (raw.some((v) => !NUMBER.test(v))) return [m.fair_err_number()];
	const [min = 0, likely = 0, max = 0] = raw.map(Number);
	if (!(min <= likely && likely <= max)) return [m.fair_err_order()];
	if (max > maximum) return [m.fair_err_max({ max: maximum.toLocaleString(getLocale()) })];
	return [];
}

export const fairSchema = z
	.object({ current: stage, with_residual: z.boolean(), residual: stage })
	.superRefine((data, ctx) => {
		const stages: FairStage[] = data.with_residual ? ['current', 'residual'] : ['current'];
		for (const s of stages) {
			for (const [key, maximum] of used(data[s])) {
				for (const message of rangeIssues(data[s][key], maximum)) {
					ctx.addIssue({ code: 'custom', message, path: [s, key, 'min'] });
				}
			}
		}
	});
export type FairForm = z.infer<typeof fairSchema>;
export type FairMessage = { type: 'success' | 'error'; text: string; fair?: FairAnalysis | null };

const blankRange = () => ({ min: '', likely: '', max: '' });
const asText = (r: FairRange | undefined) =>
	r ? { min: String(r.min), likely: String(r.likely), max: String(r.max) } : blankRange();

function stageForm(inputs: FairInputs | undefined): StageForm {
	return {
		mode: inputs?.tef ? 'tef' : 'lef',
		lef: asText(inputs?.lef),
		tef: asText(inputs?.tef),
		vulnerability: asText(inputs?.vulnerability),
		primary_loss: asText(inputs?.primary_loss),
		secondary: Boolean(inputs?.secondary_loss),
		secondary_probability: asText(inputs?.secondary_probability),
		secondary_loss: asText(inputs?.secondary_loss)
	};
}

/** The form as saved: the analysis's own inputs, or empty boxes. */
export function fairValues(analysis: FairAnalysis | null | undefined): FairForm {
	return {
		current: stageForm(analysis?.current.inputs),
		with_residual: Boolean(analysis?.residual),
		residual: stageForm(analysis?.residual?.inputs)
	};
}

function stagePayload(s: StageForm): FairInputs {
	const out: Record<string, FairRange> = {};
	for (const [key] of used(s)) {
		const r = s[key];
		out[key] = { min: Number(r.min), likely: Number(r.likely), max: Number(r.max) };
	}
	return out as unknown as FairInputs;
}

/** Form → API: only the ranges the chosen mode uses; residual only when asked for. */
export function fairPayload(data: FairForm): { current: FairInputs; residual?: FairInputs } {
	const out: { current: FairInputs; residual?: FairInputs } = { current: stagePayload(data.current) };
	if (data.with_residual) out.residual = stagePayload(data.residual);
	return out;
}

const FIELD_LABEL: Record<string, () => string> = {
	current: () => m.rs_current(),
	residual: () => m.rs_residual(),
	lef: () => m.fair_lef(),
	tef: () => m.fair_tef(),
	vulnerability: () => m.fair_vulnerability(),
	primary_loss: () => m.fair_primary_loss(),
	secondary_probability: () => m.fair_secondary_probability(),
	secondary_loss: () => m.fair_secondary_loss()
};

/** "current.lef: min ≤ likely ≤ max." → "Current · Loss events a year: min ≤ likely ≤ max." */
export function readableError(text: string): string {
	const match = /^([a-z_]+)(?:\.([a-z_]+))?: (.*)$/s.exec(text);
	if (!match) return text;
	const [, stageKey, field, rest] = match;
	const parts = [stageKey, field].filter(Boolean).map((p) => FIELD_LABEL[p!]?.() ?? p);
	return `${parts.join(' · ')}: ${rest}`;
}

/** An amount in the workspace currency, compact (1.2M): an ISO code through Intl, a symbol in front. */
export function formatMoney(value: number, currency: string): string {
	const code = currency.trim();
	if (/^[A-Z]{3}$/.test(code)) {
		try {
			return new Intl.NumberFormat(getLocale(), {
				style: 'currency',
				currency: code,
				notation: 'compact',
				maximumFractionDigits: 1
			}).format(value);
		} catch {
			// an unknown code falls through to the plain form
		}
	}
	const number = new Intl.NumberFormat(getLocale(), { notation: 'compact', maximumFractionDigits: 1 }).format(
		value
	);
	return code ? `${code}${number}` : number;
}

export interface ExceedanceLabels {
	current: string;
	residual: string;
	loss: string;
	chance: string;
}

/**
 * Loss exceedance curves: the chance (y, 0–100 %) of a year losing more than x. One axis; current
 * solid in series-1, residual dashed in series-2.
 */
export function exceedanceOption(analysis: FairAnalysis, l: ExceedanceLabels, t: ChartTokens): EChartsOption {
	const money = (v: number) => formatMoney(v, analysis.currency);
	const pct = (v: number) => `${Math.round(v)}%`;
	const line = (name: string, color: string, points: [number, number][], dashed: boolean) => ({
		name,
		type: 'line' as const,
		step: false as const,
		showSymbol: false,
		symbolSize: 8,
		lineStyle: { width: 2, color, type: dashed ? ('dashed' as const) : ('solid' as const) },
		itemStyle: { color },
		emphasis: { focus: 'series' as const },
		data: points.map(([loss, p]) => [loss, p * 100])
	});
	const series = [line(l.current, t.series1, analysis.current.results.exceedance, false)];
	if (analysis.residual) {
		series.push(line(l.residual, t.series2, analysis.residual.results.exceedance, true));
	}
	return {
		...base(t),
		legend: { ...base(t).legend, show: series.length > 1 },
		grid: { top: series.length > 1 ? 40 : 16, right: 24, bottom: 40, left: 16, containLabel: true },
		tooltip: {
			...base(t).tooltip,
			trigger: 'axis',
			axisPointer: { type: 'line', lineStyle: { color: t.muted } },
			valueFormatter: (v) => pct(Number(v))
		},
		xAxis: {
			type: 'value',
			name: l.loss,
			nameLocation: 'middle',
			nameGap: 28,
			nameTextStyle: { color: t.muted, fontSize: 12 },
			min: 0,
			...axisStyle(t),
			axisLabel: { color: t.muted, fontSize: 12, formatter: (v: number) => money(v) },
			axisPointer: { label: { formatter: ({ value }) => money(Number(value)) } },
			splitLine: { show: false }
		},
		yAxis: {
			type: 'value',
			min: 0,
			max: 100,
			...axisStyle(t),
			axisLabel: { color: t.muted, fontSize: 12, formatter: (v: number) => pct(v) }
		},
		series
	};
}

/** A curve's chance at any loss: straight between its points, 0 past its last one. */
export function chanceAt(points: [number, number][], loss: number): number {
	const first = points[0];
	if (!first) return 0;
	if (loss <= first[0]) return first[1];
	let [x0, y0] = first;
	for (const [x1, y1] of points.slice(1)) {
		if (loss <= x1) return x1 === x0 ? y1 : y0 + ((y1 - y0) * (loss - x0)) / (x1 - x0);
		[x0, y0] = [x1, y1];
	}
	return 0;
}

/** The table view: every fifth point of the current curve, with residual's chance at that loss. */
export function exceedanceRows(
	analysis: FairAnalysis
): { loss: number; current: number; residual?: number }[] {
	const residual = analysis.residual?.results.exceedance ?? [];
	return analysis.current.results.exceedance
		.filter((_, i, all) => i % 5 === 0 || i === all.length - 1)
		.map(([loss, p]) => ({
			loss,
			current: p,
			...(analysis.residual ? { residual: chanceAt(residual, loss) } : {})
		}));
}
