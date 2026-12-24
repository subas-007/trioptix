/** Display of a value by column kind: FKs by `str`, choices by label, dates in the locale (§11.2). */
import { m } from '#lib/paraglide/messages.js';
import { getLocale } from '#lib/paraglide/runtime.js';
import type { Choice, Ref } from '#lib/types.ts';
import { OBJECTIVE_LABELS, OBJECTIVES, type ColumnDef } from './crud.ts';

/** A column's value; `field` may be a dotted path (`risk_levels.current`). */
export function valueAt(row: Record<string, unknown>, field: string): unknown {
	let value: unknown = row;
	for (const part of field.split('.')) {
		if (!value || typeof value !== 'object') return undefined;
		value = (value as Record<string, unknown>)[part];
	}
	return value;
}

/** A duration in seconds as hours (or minutes under one hour), in the locale. */
export function formatDuration(seconds: unknown): string {
	if (typeof seconds !== 'number' || seconds < 0) return m.none();
	const hours = seconds / 3600;
	const [amount, unit] = hours < 1 ? [seconds / 60, 'minute'] : [hours, 'hour'];
	return new Intl.NumberFormat(getLocale(), {
		style: 'unit',
		unit,
		unitDisplay: 'short',
		maximumFractionDigits: 1
	}).format(amount);
}

function refStr(value: unknown): string {
	return value && typeof value === 'object' && 'str' in value ? String((value as Ref).str) : '';
}

export function formatDate(value: unknown): string {
	if (typeof value !== 'string' || !value) return m.none();
	const date = new Date(value);
	if (Number.isNaN(date.getTime())) return m.none();
	return new Intl.DateTimeFormat(getLocale(), { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

/** A date-only value (`YYYY-MM-DD`, Spec §7.12) in the locale, without shifting it by time zone. */
export function formatDay(value: unknown): string {
	if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return m.none();
	const date = new Date(`${value}T00:00:00Z`);
	if (Number.isNaN(date.getTime())) return m.none();
	return new Intl.DateTimeFormat(getLocale(), { dateStyle: 'medium', timeZone: 'UTC' }).format(date);
}

/** A whole percentage (0–100) in the locale; null shows as none ("—"). */
export function formatPercent(value: unknown): string {
	if (typeof value !== 'number') return m.none();
	return new Intl.NumberFormat(getLocale(), { style: 'percent', maximumFractionDigits: 0 }).format(
		value / 100
	);
}

/** A score with one decimal (§7.4); null shows as none. */
export function formatScore(value: unknown): string {
	if (typeof value !== 'number') return m.none();
	return new Intl.NumberFormat(getLocale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(
		value
	);
}

function formatAmount(value: unknown): string {
	return typeof value === 'number' ? new Intl.NumberFormat(getLocale()).format(value) : '0';
}

export function formatValue(col: ColumnDef, value: unknown, choices: Record<string, Choice[]> = {}): string {
	switch (col.kind) {
		case 'cost': {
			if (!value || typeof value !== 'object') return m.none();
			const cost = value as { build?: unknown; run?: unknown };
			return m.cost_value({ build: formatAmount(cost.build), run: formatAmount(cost.run) });
		}
		case 'fk':
			return refStr(value) || m.none();
		case 'm2m':
			return Array.isArray(value) && value.length ? value.map(refStr).join(', ') : m.none();
		case 'codenames':
			return Array.isArray(value) && value.length ? value.join(', ') : m.none();
		case 'bool':
			return value ? m.yes() : m.no();
		case 'date':
			return formatDate(value);
		case 'day':
			return formatDay(value);
		case 'percent':
			return formatPercent(value);
		case 'choice': {
			const found = choices[col.choices ?? '']?.find((c) => String(c.value) === String(value));
			return found?.label ?? (value ? String(value) : m.none());
		}
		case 'objectives': {
			// {confidentiality: 3, …} in the display scale, in the stored order.
			if (!value || typeof value !== 'object') return m.none();
			const levels = value as Record<string, unknown>;
			const scale = choices[col.choices ?? ''] ?? [];
			const parts = OBJECTIVES.filter((name) => typeof levels[name] === 'number').map((name) => {
				const label = scale.find((c) => String(c.value) === String(levels[name]))?.label;
				return `${OBJECTIVE_LABELS[name]()}: ${label ?? String(levels[name])}`;
			});
			return parts.length ? parts.join(', ') : m.none();
		}
		case 'duration': {
			const objectives = (value as { objectives?: Record<string, { value?: unknown }> } | null)?.objectives;
			if (!objectives) return m.none();
			const parts = (['rpo', 'rto', 'mtd'] as const)
				.filter((k) => typeof objectives[k]?.value === 'number')
				.map((k) => `${k.toUpperCase()}: ${formatDuration(objectives[k]?.value)}`);
			return parts.length ? parts.join(', ') : m.none();
		}
		case 'references': {
			if (!Array.isArray(value) || !value.length) return m.none();
			return value
				.map((r: { ref_id?: unknown; is_kev?: unknown }) =>
					r.is_kev ? `${String(r.ref_id)} (${m.ref_is_kev()})` : String(r.ref_id)
				)
				.join(', ');
		}
		case 'evidenceRefs': {
			if (!Array.isArray(value) || !value.length) return m.none();
			const kinds = choices[col.choices ?? ''] ?? [];
			return value
				.map((r: { kind?: unknown; reference?: unknown; valid_until?: unknown }) => {
					const kind = kinds.find((k) => k.value === r.kind)?.label ?? String(r.kind);
					const ref = r.reference ? `: ${String(r.reference)}` : '';
					const until = r.valid_until
						? ` (${m.vr_valid_until_short({ date: formatDay(r.valid_until) })})`
						: '';
					return `${kind}${ref}${until}`;
				})
				.join('; ');
		}
		case 'option': {
			const list = Array.isArray(value)
				? value
				: value === null || value === undefined || value === ''
					? []
					: [value];
			if (!list.length) return m.none();
			return list
				.map(
					(v) =>
						(col.options ?? choices[col.choices ?? ''])?.find((o) => String(o.value) === String(v))?.label ??
						String(v)
				)
				.join(', ');
		}
		case 'risk':
			return value && typeof value === 'object' && 'name' in value
				? String((value as { name: unknown }).name)
				: m.risk_not_rated();
		default:
			return value === null || value === undefined || value === '' ? m.none() : String(value);
	}
}

/** A file size in the locale: bytes, kB or MB (powers of 1024, one decimal above bytes). */
export function formatBytes(value: unknown): string {
	if (typeof value !== 'number' || value < 0) return m.none();
	const units = ['byte', 'kilobyte', 'megabyte', 'gigabyte'] as const;
	let size = value;
	let unit = 0;
	while (size >= 1024 && unit < units.length - 1) {
		size /= 1024;
		unit += 1;
	}
	return new Intl.NumberFormat(getLocale(), {
		style: 'unit',
		unit: units[unit],
		unitDisplay: 'short',
		maximumFractionDigits: unit === 0 ? 0 : 1
	}).format(size);
}

/** "Max Manager <max@corp.test>, Ana <ana@corp.test>" → "Max Manager, Ana": a list shows people by name. */
export function withoutEmails(text: string): string {
	return text.replace(/\s*<[^<>\s]+@[^<>\s]+>/g, '');
}
