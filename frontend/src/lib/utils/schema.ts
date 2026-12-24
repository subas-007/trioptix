/** zod schemas built from the registry, one per model and mode (Spec §11.2 ModelForm). */
import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';
import type { ApiObject, Ref } from '#lib/types.ts';
import { formFields, type FieldDef, type ModelDef } from './crud.ts';
import { customIdOf } from './formSchema.ts';

const cache = new Map<string, z.ZodObject>();

/** Pattern and bounds from the form definition (release 2): length for text, value for numbers. */
function ruled(s: z.ZodString, field: FieldDef): z.ZodString {
	const rule = field.rule;
	if (!rule) return s;
	if (rule.regex) {
		try {
			const re = new RegExp(`^(?:${rule.regex})$`);
			s = s.regex(re, { error: () => rule.message || m.fs_pattern_mismatch() });
		} catch {
			// The API checked the pattern when it was saved; a JS-only incompatibility is left to it.
		}
	}
	if (rule.min !== undefined)
		s = s.min(rule.min, { error: () => rule.message || m.fs_min_length({ min: rule.min ?? 0 }) });
	if (rule.max !== undefined)
		s = s.max(rule.max, { error: () => rule.message || m.too_long({ max: rule.max ?? 0 }) });
	return s;
}

function fieldSchema(field: FieldDef, mode: 'create' | 'edit'): z.ZodType {
	const required = field.required ?? false;
	switch (field.kind) {
		case 'checkbox':
			return z.boolean().default(false);
		case 'number': {
			let n = field.shape === 'hours' ? z.number().min(0, { error: () => m.not_negative() }) : z.number();
			const rule = field.rule;
			if (rule?.min !== undefined)
				n = n.min(rule.min, { error: () => rule.message || m.fs_min_value({ min: rule.min ?? 0 }) });
			if (rule?.max !== undefined)
				n = n.max(rule.max, { error: () => rule.message || m.fs_max_value({ max: rule.max ?? 0 }) });
			return required ? n : n.optional();
		}
		case 'multiselect': {
			let arr = z.array(z.string());
			if (required) arr = arr.min(1, { error: () => m.required() });
			return arr.default([]);
		}
		case 'url': {
			const link = z
				.string()
				.trim()
				.regex(/^https?:\/\/\S+$/i, { error: () => m.fs_invalid_url() })
				.max(2048, { error: () => m.too_long({ max: 2048 }) });
			return required ? link : z.union([z.literal(''), link]).default('');
		}
		case 'references':
		case 'evidenceRefs':
			// The editor keeps the list as JSON in one hidden input (the form travels as FormData).
			return z.string().default('[]');
		case 'm2m':
		case 'codenames': {
			const arr = z.array(z.string());
			return (required ? arr.min(1, { error: () => m.required() }) : arr).default([]);
		}
		case 'date': {
			const day = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, { error: () => m.invalid_date() });
			return required ? day : z.union([z.literal(''), day]).default('');
		}
		case 'email': {
			const email = z.email({ error: () => m.invalid_email() });
			return required ? email : z.union([z.literal(''), email]).default('');
		}
		case 'password':
			// Optional on create: a user without one signs in only after an administrator sets it.
			return mode === 'create' && !required
				? z.union([z.literal(''), z.string().min(12, { error: () => m.password_too_short() })]).default('')
				: z.string().min(12, { error: () => m.password_too_short() });
		default: {
			let s = z.string();
			if (field.maxLength)
				s = s.max(field.maxLength, { error: () => m.too_long({ max: field.maxLength ?? 0 }) });
			if (field.rule) {
				// A rule applies to what was typed; an optional field may stay empty.
				const checked = ruled(z.string().trim(), field);
				return required
					? s
							.trim()
							.min(1, { error: () => m.required() })
							.pipe(checked)
					: z.union([z.literal(''), s.pipe(checked)]).default('');
			}
			return required ? s.trim().min(1, { error: () => m.required() }) : s.default('');
		}
	}
}

export function schemaFor(def: ModelDef, mode: 'create' | 'edit'): z.ZodObject {
	const key = `${def.urlModel}:${mode}:${def.schemaVersion ?? ''}`;
	const hit = cache.get(key);
	if (hit) return hit;
	const shape: Record<string, z.ZodType> = {};
	for (const field of formFields(def, mode)) shape[field.name] = fieldSchema(field, mode);
	const schema = z.object(shape);
	cache.set(key, schema);
	return schema;
}

function isRef(value: unknown): value is Ref {
	return typeof value === 'object' && value !== null && 'id' in value;
}

/** API object → form values: refs become ids. Also returns the labels of those refs. */
export function toFormValues(
	def: ModelDef,
	obj: ApiObject
): { values: Record<string, unknown>; refs: Record<string, string> } {
	const values: Record<string, unknown> = {};
	const refs: Record<string, string> = {};
	const customValues = (obj.custom_fields ?? {}) as Record<string, unknown>;
	for (const field of formFields(def, 'edit')) {
		const customId = customIdOf(field.name);
		const raw = customId
			? customValues[customId]
			: field.path
				? nested(obj, field.path, field.shape)
				: obj[field.name];
		if (field.shape === 'hours') {
			values[field.name] = typeof raw === 'number' ? raw / 3600 : undefined;
		} else if (field.kind === 'references' || field.kind === 'evidenceRefs') {
			values[field.name] = JSON.stringify(Array.isArray(raw) ? raw : []);
		} else if (field.kind === 'fk') {
			values[field.name] = isRef(raw) ? raw.id : '';
			if (isRef(raw)) refs[raw.id] = raw.str;
		} else if (field.kind === 'm2m') {
			const list = Array.isArray(raw) ? raw.filter(isRef) : [];
			values[field.name] = list.map((r) => r.id);
			for (const r of list) refs[r.id] = r.str;
		} else if (field.kind === 'codenames' || field.kind === 'multiselect') {
			values[field.name] = Array.isArray(raw) ? raw.map(String) : [];
		} else if (field.kind === 'number') {
			// Decimals arrive as text ("7.5").
			const n = typeof raw === 'string' && raw.trim() !== '' ? Number(raw) : raw;
			values[field.name] = typeof n === 'number' && Number.isFinite(n) ? n : undefined;
		} else if (field.kind === 'checkbox') {
			values[field.name] = Boolean(raw);
		} else if (field.kind === 'select') {
			// Choice values may be integers (priority); the form holds them as text, like the options.
			values[field.name] = raw === null || raw === undefined ? '' : String(raw);
		} else {
			values[field.name] = raw ?? '';
		}
	}
	return { values, refs };
}

/** Whether a field applies to the values in the form (`showIf`). */
export function isShown(field: FieldDef, data: Record<string, unknown>): boolean {
	return !field.showIf || String(data[field.showIf.field] ?? '') === field.showIf.equals;
}

/** Form values → API payload: empty optional values are left out, or null for an optional FK on edit. */
export function toPayload(
	def: ModelDef,
	mode: 'create' | 'edit',
	data: Record<string, unknown>
): Record<string, unknown> {
	const payload: Record<string, unknown> = {};
	const groups: Record<string, Record<string, unknown>> = {};
	const shaped = new Set<string>();
	const custom: Record<string, unknown> = {};
	for (const field of formFields(def, mode)) {
		const shown = isShown(field, data);
		const value = shown ? data[field.name] : undefined;
		const customId = customIdOf(field.name);
		if (customId) {
			// Release 2: custom values travel together; an emptied one is cleared on edit.
			const empty =
				value === '' || value === undefined || value === null || (Array.isArray(value) && !value.length);
			if (!empty) custom[customId] = value;
			else if (mode === 'edit') custom[customId] = null;
			continue;
		}
		if (field.path) {
			// Members of a JSON field travel together: {cost: {build, run}}; all empty clears it on edit.
			const [key, member] = field.path;
			groups[key] ??= {};
			if (field.shape) shaped.add(key);
			if (value !== '' && value !== undefined && value !== null)
				groups[key][member] = shapeMember(field, value);
			continue;
		}
		if (!shown) {
			// A field that no longer applies is cleared on edit (a supporting asset turned primary loses its parents).
			if (mode === 'edit' && field.kind === 'm2m') payload[field.name] = [];
			continue;
		}
		if (field.kind === 'references' || field.kind === 'evidenceRefs') {
			const list = parseList(value);
			if (list.length || mode === 'edit') payload[field.name] = list;
			continue;
		}
		if (value === '' || value === undefined) {
			// Clearing a text on edit is a change; an optional nullable FK is sent as null.
			if (mode === 'edit' && (field.kind === 'text' || field.kind === 'textarea')) payload[field.name] = '';
			else if (field.kind === 'fk' && field.nullable) payload[field.name] = null;
			else if (mode === 'edit' && field.kind === 'select' && field.nullable) payload[field.name] = null;
			else if (mode === 'edit' && field.kind === 'select' && field.blank) payload[field.name] = '';
			else if (mode === 'edit' && field.kind === 'date') payload[field.name] = null;
			else if (mode === 'edit' && field.kind === 'number' && field.nullable) payload[field.name] = null;
			continue;
		}
		payload[field.name] = value;
	}
	if (Object.keys(custom).length) payload.custom_fields = custom;
	for (const [key, members] of Object.entries(groups)) {
		const filled = Object.keys(members).length > 0;
		if (shaped.has(key)) {
			if (filled) payload[key] = { objectives: members };
			else if (mode === 'edit') payload[key] = {};
		} else if (filled) payload[key] = members;
		else if (mode === 'edit') payload[key] = null;
	}
	return payload;
}

function shapeMember(field: FieldDef, value: unknown): unknown {
	if (field.shape === 'objective') return { value: Number(value), is_enabled: true };
	if (field.shape === 'hours') return { value: Math.round(Number(value) * 3600) };
	return value;
}

function parseList(value: unknown): unknown[] {
	if (typeof value !== 'string' || !value) return [];
	try {
		const parsed: unknown = JSON.parse(value);
		return Array.isArray(parsed) ? parsed : [];
	} catch {
		return [];
	}
}

function nested(obj: ApiObject, [key, member]: [string, string], shape?: FieldDef['shape']): unknown {
	let holder = obj[key];
	if (shape) {
		// {objectives: {member: {value}}}
		holder =
			holder && typeof holder === 'object' ? (holder as Record<string, unknown>).objectives : undefined;
	}
	const item = holder && typeof holder === 'object' ? (holder as Record<string, unknown>)[member] : undefined;
	if (!shape) return item;
	return item && typeof item === 'object' ? (item as Record<string, unknown>).value : undefined;
}
