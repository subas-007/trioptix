/** The Form customizer's working copy (release 2, request 2): rows in form order, saved as a definition. */
import type { Choice } from '#lib/types.ts';
import type { FieldType, SchemaField, ValidationRule } from './formSchema.ts';

export interface BuiltinInfo {
	name: string;
	label: string;
	type: FieldType | 'link';
	platformRequired: boolean;
	hint: string;
}

export interface Row {
	fieldId: string;
	builtin: boolean;
	/** The code's label (built-in) — shown when no new label is set. */
	baseLabel: string;
	label: string;
	type: FieldType | 'link';
	/** The platform requires it: always required, never hidden. */
	platformRequired: boolean;
	required: boolean;
	placeholder: string;
	helpText: string;
	baseHint: string;
	options: Choice[];
	rule: ValidationRule;
	archived: boolean;
	/** Added in this session, not saved yet: its id and type may still change. */
	isNew?: boolean;
}

export function buildRows(builtins: BuiltinInfo[], fields: SchemaField[]): Row[] {
	const byId = new Map(fields.map((f) => [f.fieldId, f]));
	const listed = new Set(fields.filter((f) => f.builtin).map((f) => f.fieldId));
	const builtinRow = (b: BuiltinInfo): Row => {
		const f = byId.get(b.name);
		return {
			fieldId: b.name,
			builtin: true,
			baseLabel: b.label,
			label: f?.label ?? '',
			type: b.type,
			platformRequired: b.platformRequired,
			required: b.platformRequired || Boolean(f?.required),
			placeholder: f?.placeholder ?? '',
			helpText: f?.helpText ?? '',
			baseHint: b.hint,
			options: [],
			rule: f?.validationRule ?? {},
			archived: !b.platformRequired && Boolean(f?.archived)
		};
	};
	const rows: Row[] = builtins.filter((b) => !listed.has(b.name)).map(builtinRow);
	const known = new Map(builtins.map((b) => [b.name, b]));
	for (const f of fields) {
		if (f.builtin) {
			const b = known.get(f.fieldId);
			if (b) rows.push(builtinRow(b));
			continue;
		}
		rows.push({
			fieldId: f.fieldId,
			builtin: false,
			baseLabel: f.fieldId,
			label: f.label ?? '',
			type: f.type ?? 'text',
			platformRequired: false,
			required: Boolean(f.required),
			placeholder: f.placeholder ?? '',
			helpText: f.helpText ?? '',
			baseHint: '',
			options: f.options ?? [],
			rule: f.validationRule ?? {},
			archived: Boolean(f.archived)
		});
	}
	return rows;
}

function cleanRule(rule: ValidationRule): ValidationRule | undefined {
	const out: ValidationRule = {};
	if (rule.regex?.trim()) out.regex = rule.regex.trim();
	if (typeof rule.min === 'number' && Number.isFinite(rule.min)) out.min = rule.min;
	if (typeof rule.max === 'number' && Number.isFinite(rule.max)) out.max = rule.max;
	if (rule.message?.trim()) out.message = rule.message.trim();
	return Object.keys(out).length ? out : undefined;
}

/** Every field, in order: the API keeps the definition exactly as the form shows it. */
export function toDefinition(rows: Row[]): { fields: SchemaField[] } {
	return {
		fields: rows.map((r) => {
			const rule = cleanRule(r.rule);
			if (r.builtin) {
				const f: SchemaField = { fieldId: r.fieldId, builtin: true };
				if (r.label.trim() && r.label.trim() !== r.baseLabel) f.label = r.label.trim();
				if (r.helpText.trim()) f.helpText = r.helpText.trim();
				if (r.placeholder.trim()) f.placeholder = r.placeholder.trim();
				if (!r.platformRequired && r.required) f.required = true;
				if (!r.platformRequired && r.archived) f.archived = true;
				if (rule) f.validationRule = rule;
				return f;
			}
			const f: SchemaField = {
				fieldId: r.fieldId,
				builtin: false,
				label: r.label.trim(),
				type: r.type as FieldType,
				required: r.required,
				archived: r.archived
			};
			if (r.helpText.trim()) f.helpText = r.helpText.trim();
			if (r.placeholder.trim()) f.placeholder = r.placeholder.trim();
			if (r.type === 'select' || r.type === 'multi-select')
				f.options = r.options
					.map((o) => ({ value: o.value.trim(), label: o.label.trim() || o.value.trim() }))
					.filter((o) => o.value);
			if (rule) f.validationRule = rule;
			return f;
		})
	};
}

/** Move the row at `from` to `to` (drag and drop, or the up/down buttons). */
export function moveRow(rows: Row[], from: number, to: number): Row[] {
	if (from === to || from < 0 || to < 0 || from >= rows.length || to >= rows.length) return rows;
	const next = [...rows];
	const [row] = next.splice(from, 1);
	if (row) next.splice(to, 0, row);
	return next;
}

/** What the rule's min / max bound for a type. */
export function ruleUnit(type: FieldType | 'link'): 'length' | 'value' | 'count' | null {
	if (type === 'text' || type === 'textarea' || type === 'email' || type === 'url') return 'length';
	if (type === 'number') return 'value';
	if (type === 'multi-select') return 'count';
	return null;
}

export function hasPattern(type: FieldType | 'link'): boolean {
	return type === 'text' || type === 'textarea' || type === 'email' || type === 'url';
}
