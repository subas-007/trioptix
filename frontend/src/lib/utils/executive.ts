/**
 * Executive overview (release 2, request 7): the four charts above the dashboard, as ECharts
 * options built from GET /analytics/executive/ and the chart tokens in app.css. Kept apart from the
 * component so the shape of each chart is unit-tested without a browser.
 *
 * Colour jobs (dataviz method; palettes validated per scheme, see app.css):
 * - risk trend: above tolerance in the severity "high", other rated risks and not rated in greys;
 * - vulnerability aging: the one-hue severity ramp, critical at the bottom of each stack;
 * - patch compliance: the patch states (deployed, overdue, pending), never the severity reds;
 * - vendor tiers: one context grey — bar length carries the count, the axis names the tier.
 */
import type { EChartsOption } from 'echarts';

export const RANGES = [30, 90, 180, 365] as const;
export type Range = (typeof RANGES)[number];
export const DEFAULT_RANGE: Range = 90;

export interface TrendPoint {
	date: string;
	scenarios: number;
	rated: number;
	high: number;
}
export interface Executive {
	today: string;
	risk_trend: { days: number; points: TrendPoint[] } | null;
	vulnerability_aging: {
		bands: { band: AgeBand; by_severity: Record<string, number> }[];
		total: number;
	} | null;
	patch_compliance: {
		total: number;
		deployed: number;
		overdue: number;
		pending: number;
		compliance: number | null;
	} | null;
	vendor_tiers: { by_tier: Record<Tier, number>; total: number } | null;
}
export type AgeBand = '0_30' | '31_60' | '61_90' | 'over_90';
export type Tier = 'critical' | 'high' | 'medium' | 'low';
export const TIERS: Tier[] = ['critical', 'high', 'medium', 'low'];
/** Vulnerability.Severity values, worst first (the stack's bottom). */
export const SEVERITIES = [
	{ key: '3', name: 'critical' },
	{ key: '2', name: 'high' },
	{ key: '1', name: 'medium' },
	{ key: '0', name: 'low' }
] as const;
export type SeverityName = (typeof SEVERITIES)[number]['name'];

export function parseRange(raw: string | null): Range {
	const n = Number(raw);
	return (RANGES as readonly number[]).includes(n) ? (n as Range) : DEFAULT_RANGE;
}

export interface ChartTokens {
	font: string;
	text: string;
	muted: string;
	grid: string;
	surface: string;
	series1: string;
	series2: string;
	riskHigh: string;
	sev: Record<SeverityName, string>;
	success: string;
	warning: string;
	neutral: string;
	context: string;
	faint: string;
	shadow: string;
	animate: boolean;
}

/** The tokens as the element sees them now: the scheme decides, so re-read on every theme change. */
export function readTokens(el: Element): ChartTokens {
	const css = getComputedStyle(el);
	const v = (name: string) => css.getPropertyValue(name).trim();
	return {
		font: v('--font-sans') || 'sans-serif',
		text: v('--color-text'),
		muted: v('--color-text-muted'),
		grid: v('--color-border'),
		surface: v('--color-surface'),
		series1: v('--chart-series-1'),
		series2: v('--chart-series-2'),
		riskHigh: v('--chart-risk-high'),
		sev: {
			critical: v('--chart-sev-critical'),
			high: v('--chart-sev-high'),
			medium: v('--chart-sev-medium'),
			low: v('--chart-sev-low')
		},
		success: v('--chart-success'),
		warning: v('--chart-warning'),
		neutral: v('--chart-neutral'),
		context: v('--chart-context'),
		faint: v('--chart-faint'),
		shadow: v('--shadow-raised'),
		animate: !matchMedia('(prefers-reduced-motion: reduce)').matches
	};
}

/** What every chart shares: type, recessive axes and grid, the tooltip as a raised surface. */
export function base(t: ChartTokens): EChartsOption {
	return {
		animation: t.animate,
		animationDuration: 400,
		animationDurationUpdate: 300,
		textStyle: { fontFamily: t.font, color: t.text },
		legend: {
			top: 0,
			left: 0,
			icon: 'roundRect',
			itemWidth: 12,
			itemHeight: 8,
			itemGap: 16,
			textStyle: { color: t.text, fontSize: 12 },
			inactiveColor: t.grid
		},
		tooltip: {
			backgroundColor: t.surface,
			borderColor: t.grid,
			borderWidth: 1,
			padding: [8, 12],
			textStyle: { color: t.text, fontSize: 12 },
			extraCssText: `box-shadow: ${t.shadow}; border-radius: 6px;`
		}
	};
}

export function axisStyle(t: ChartTokens) {
	return {
		axisLine: { lineStyle: { color: t.grid } },
		axisTick: { show: false },
		axisLabel: { color: t.muted, fontSize: 12 },
		splitLine: { lineStyle: { color: t.grid, type: 'dashed' as const } }
	};
}

export interface TrendLabels {
	high: string;
	other: string;
	unrated: string;
}

/** Stacked areas over time: high on top of the other rated risks, not rated at the base. */
export function trendOption(points: TrendPoint[], l: TrendLabels, t: ChartTokens): EChartsOption {
	const series = (name: string, color: string, value: (p: TrendPoint) => number, z: number) => ({
		name,
		type: 'line' as const,
		stack: 'risks',
		smooth: 0.2,
		showSymbol: false,
		symbolSize: 8,
		z,
		lineStyle: { width: 2, color },
		itemStyle: { color },
		areaStyle: { color, opacity: 0.16 },
		emphasis: { focus: 'series' as const },
		data: points.map((p) => [p.date, value(p)])
	});
	return {
		...base(t),
		grid: { top: 40, right: 16, bottom: 24, left: 40 },
		tooltip: {
			...base(t).tooltip,
			trigger: 'axis',
			axisPointer: { type: 'line', lineStyle: { color: t.muted } }
		},
		// One label format and no two labels on top of each other (a month's first day came out bold
		// beside its neighbours, "29Nov 5"): the axis shows "Nov 29" and drops what would collide.
		xAxis: {
			type: 'time',
			...axisStyle(t),
			axisLabel: { ...axisStyle(t).axisLabel, hideOverlap: true, formatter: '{MMM} {d}' },
			splitNumber: 6,
			splitLine: { show: false }
		},
		yAxis: { type: 'value', minInterval: 1, ...axisStyle(t) },
		// Above tolerance is stacked first, from zero, so its red line is its own count; the others
		// stack on it as context and the top line is the total (a stacked red line on top read as
		// "8 above tolerance" when 3 were). Most severe first, as in the description and the table.
		series: [
			series(l.high, t.riskHigh, (p) => p.high, 3),
			series(l.other, t.context, (p) => p.rated - p.high, 2),
			series(l.unrated, t.faint, (p) => p.scenarios - p.rated, 1)
		]
	};
}

/** Stacked bars per age band, one segment per severity (worst at the bottom). */
export function agingOption(
	bands: NonNullable<Executive['vulnerability_aging']>['bands'],
	bandLabel: (b: AgeBand) => string,
	sevLabel: (s: SeverityName) => string,
	t: ChartTokens
): EChartsOption {
	return {
		...base(t),
		grid: { top: 40, right: 16, bottom: 24, left: 40 },
		tooltip: { ...base(t).tooltip, trigger: 'axis', axisPointer: { type: 'shadow' } },
		xAxis: {
			type: 'category',
			data: bands.map((b) => bandLabel(b.band)),
			...axisStyle(t),
			splitLine: { show: false }
		},
		yAxis: { type: 'value', minInterval: 1, ...axisStyle(t) },
		series: SEVERITIES.map((s, i) => ({
			name: sevLabel(s.name),
			type: 'bar' as const,
			stack: 'age',
			barMaxWidth: 40,
			itemStyle: {
				color: t.sev[s.name],
				borderColor: t.surface,
				borderWidth: 1,
				// the stack's top segment carries the rounded data-end
				borderRadius: i === SEVERITIES.length - 1 ? [4, 4, 0, 0] : 0
			},
			emphasis: { focus: 'series' as const },
			data: bands.map((b) => b.by_severity[s.key] ?? 0)
		}))
	};
}

export interface PatchLabels {
	deployed: string;
	overdue: string;
	pending: string;
	compliance: string;
}

/** A donut of the patch states, the compliance share written in its centre. */
export function patchOption(
	p: NonNullable<Executive['patch_compliance']>,
	l: PatchLabels,
	percent: string,
	t: ChartTokens
): EChartsOption {
	return {
		...base(t),
		legend: { ...base(t).legend, top: undefined, bottom: 0, left: 'center' },
		tooltip: { ...base(t).tooltip, trigger: 'item', formatter: '{b}: {c} ({d}%)' },
		title: {
			text: percent,
			subtext: l.compliance,
			left: 'center',
			top: '36%',
			itemGap: 4,
			textStyle: { color: t.text, fontSize: 24, fontWeight: 600, fontFamily: t.font },
			subtextStyle: { color: t.muted, fontSize: 12, fontFamily: t.font }
		},
		series: [
			{
				type: 'pie',
				radius: ['56%', '76%'],
				center: ['50%', '45%'],
				avoidLabelOverlap: true,
				padAngle: 1,
				itemStyle: { borderColor: t.surface, borderWidth: 2, borderRadius: 4 },
				label: { show: true, color: t.text, fontSize: 12, formatter: '{c}' },
				labelLine: { lineStyle: { color: t.grid } },
				emphasis: { scaleSize: 4 },
				data: [
					{ name: l.deployed, value: p.deployed, itemStyle: { color: t.success } },
					{ name: l.overdue, value: p.overdue, itemStyle: { color: t.warning } },
					{ name: l.pending, value: p.pending, itemStyle: { color: t.neutral } }
				].filter((d) => d.value > 0)
			}
		]
	};
}

/** One bar per criticality tier, most critical first, the count written on each. */
export function tierOption(
	byTier: Record<Tier, number>,
	tierLabel: (tier: Tier) => string,
	seriesName: string,
	t: ChartTokens
): EChartsOption {
	return {
		...base(t),
		legend: { show: false },
		grid: { top: 16, right: 40, bottom: 8, left: 8, containLabel: true },
		tooltip: { ...base(t).tooltip, trigger: 'axis', axisPointer: { type: 'shadow' } },
		xAxis: { type: 'value', minInterval: 1, ...axisStyle(t) },
		yAxis: {
			type: 'category',
			inverse: true,
			data: TIERS.map(tierLabel),
			...axisStyle(t),
			axisLabel: { color: t.text, fontSize: 12 },
			splitLine: { show: false }
		},
		series: [
			{
				name: seriesName,
				type: 'bar',
				barMaxWidth: 24,
				itemStyle: { color: t.context, borderRadius: [0, 4, 4, 0] },
				label: { show: true, position: 'right', color: t.text, fontSize: 12 },
				data: TIERS.map((tier) => byTier[tier] ?? 0)
			}
		]
	};
}

/** Whether a block has anything to draw (the panel shows its empty state otherwise). */
export function isEmpty(block: Executive[keyof Omit<Executive, 'today'>]): boolean {
	if (!block) return true;
	if ('points' in block) return block.points.every((p) => p.scenarios === 0);
	return block.total === 0;
}
