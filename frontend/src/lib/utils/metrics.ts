/**
 * R3-5 custom metrics: the shapes the API returns, and the pure helpers the metric pages and the
 * dashboard tiles use (the value as text, the trend over the history, the payload a save sends).
 */
import type { Choice, Ref } from '#lib/types.ts';

export type Aggregate = 'count' | 'sum' | 'avg';
export type Direction = 'higher' | 'lower';
export type MetricState = 'on_target' | 'off_target' | 'no_target' | 'off';

export interface MetricPoint {
	date: string;
	value: number | null;
}

export interface Metric {
	id: string;
	ref_id: string;
	name: string;
	description: string;
	folder: Ref;
	source: string;
	aggregate: Aggregate;
	field: string;
	filters: Record<string, string | string[]>;
	target: number | null;
	direction: Direction;
	unit: string;
	on_dashboard: boolean;
	value: number | null;
	state: MetricState;
	/** Null when the viewer can't see the source over the metric's whole domain. */
	history: MetricPoint[] | null;
	permissions?: { change: boolean; delete: boolean };
}

export interface FilterSpec {
	id: string;
	label: string;
	kind: 'choice' | 'boolean' | 'related' | 'text';
	choices?: Choice[];
	model?: string;
}

export interface Source {
	key: string;
	label: string;
	fields: { id: string; label: string }[];
	filters: FilterSpec[];
}

/** The value as shown: whole numbers as they are, others to two places, with the unit. */
export function formatMetric(value: number | null, unit = ''): string {
	if (value === null) return '—';
	const text = Number.isInteger(value)
		? value.toLocaleString('en')
		: value.toLocaleString('en', { maximumFractionDigits: 2 });
	return unit ? `${text} ${unit}` : text;
}

/** The change from the first known point of the history to the value now; null without one. */
export function trendOf(
	history: MetricPoint[] | null,
	value: number | null
): { delta: number; since: string } | null {
	if (value === null || !history) return null;
	const first = history.find((p) => p.value !== null);
	if (!first || first.value === null) return null;
	return { delta: Math.round((value - first.value) * 100) / 100, since: first.date };
}

/** Whether a change is for the better, given the metric's direction (null: no change). */
export function isBetter(delta: number, direction: Direction): boolean | null {
	if (delta === 0) return null;
	return direction === 'higher' ? delta > 0 : delta < 0;
}

export interface FilterRow {
	id: string;
	/** Several values for a choice filter, one for the others. */
	values: string[];
}

export interface MetricDraft {
	name: string;
	description: string;
	folder: string;
	source: string;
	aggregate: Aggregate;
	field: string;
	filters: FilterRow[];
	target: string;
	direction: Direction;
	unit: string;
	on_dashboard: boolean;
}

export function draftOf(m: Metric | null, folder = ''): MetricDraft {
	return {
		name: m?.name ?? '',
		description: m?.description ?? '',
		folder: m?.folder.id ?? folder,
		source: m?.source ?? 'applied-controls',
		aggregate: m?.aggregate ?? 'count',
		field: m?.field ?? '',
		filters: Object.entries(m?.filters ?? {}).map(([id, v]) => ({
			id,
			values: Array.isArray(v) ? [...v] : [v]
		})),
		target: m?.target === null || m?.target === undefined ? '' : String(m.target),
		direction: m?.direction ?? 'higher',
		unit: m?.unit ?? '',
		on_dashboard: m?.on_dashboard ?? true
	};
}

/** What a save sends: filters without an empty row, one value as itself, several as a list. */
export function payloadOf(d: MetricDraft): Record<string, unknown> {
	const filters: Record<string, string | string[]> = {};
	for (const row of d.filters) {
		const values = row.values.map((v) => v.trim()).filter(Boolean);
		if (!row.id || !values.length) continue;
		filters[row.id] = values.length === 1 ? values[0]! : values;
	}
	const target = d.target.trim() === '' ? null : Number(d.target);
	return {
		name: d.name.trim(),
		description: d.description,
		folder: d.folder,
		source: d.source,
		aggregate: d.aggregate,
		field: d.aggregate === 'count' ? '' : d.field,
		filters,
		target: target === null || Number.isNaN(target) ? null : target,
		direction: d.direction,
		unit: d.unit.trim(),
		on_dashboard: d.on_dashboard
	};
}

/** The feeds for reporting tools, at `/api/feeds/<key>/` (JSON) and `…/csv/`. */
export const FEEDS = [
	'audits',
	'requirement-results',
	'applied-controls',
	'risk-scenarios',
	'vendors',
	'metric-history'
] as const;

/** Power Query (M) for one feed, the token kept in a parameter named Token. */
export function powerQuery(origin: string, feed: string): string {
	return [
		'let',
		`    Source = Json.Document(Web.Contents("${origin}/api/feeds/${feed}/", [Headers = [Authorization = "Token " & Token]])),`,
		'    Rows = Table.FromRecords(Source)',
		'in',
		'    Rows'
	].join('\n');
}
