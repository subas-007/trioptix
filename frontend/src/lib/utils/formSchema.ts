/**
 * Form definitions an administrator customises (release 2, request 2). The registry (crud.ts) is
 * the code's default form; `applySchema` lays the module's definition over it: new labels, help,
 * placeholders, Required and order for built-in fields, hidden optional fields, and custom fields
 * whose values travel in the record's `custom_fields`. The API checks the same definition.
 */
import { m } from '#lib/paraglide/messages.js';
import type { Choice } from '#lib/types.ts';
import type { ColumnDef, FieldDef, FieldKind, ModelDef, UrlModel } from './crud.ts';

export const FIELD_TYPES = [
	'text',
	'textarea',
	'number',
	'select',
	'multi-select',
	'date',
	'toggle',
	'url',
	'email',
	'file'
] as const;
export type FieldType = (typeof FIELD_TYPES)[number];

export interface ValidationRule {
	regex?: string;
	min?: number;
	max?: number;
	message?: string;
}

export interface SchemaField {
	fieldId: string;
	builtin?: boolean;
	label?: string;
	type?: FieldType;
	required?: boolean;
	placeholder?: string;
	helpText?: string;
	options?: Choice[];
	validationRule?: ValidationRule;
	archived?: boolean;
}

export interface FormSchema {
	module: string;
	definition: { fields: SchemaField[] };
	version: number;
	can_change: boolean;
}

/** The modules whose forms can be customised (as the API's customization.engine.MODULES). */
export const CUSTOMIZABLE: UrlModel[] = [
	'perimeters',
	'compliance-assessments',
	'applied-controls',
	'evidences',
	'assets',
	'vulnerabilities',
	'risk-assessments',
	'risk-scenarios',
	'patches',
	'threat-intel',
	'vendors',
	'vendor-reviews',
	'vendor-findings'
];

/** A custom field's form input name (kept apart from built-in names). */
export const CUSTOM_PREFIX = 'cf__';

export function isCustomizable(urlModel: string): boolean {
	return (CUSTOMIZABLE as string[]).includes(urlModel);
}

const KIND_OF: Record<FieldType, FieldKind> = {
	text: 'text',
	textarea: 'textarea',
	number: 'number',
	select: 'select',
	'multi-select': 'multiselect',
	date: 'date',
	toggle: 'checkbox',
	url: 'url',
	email: 'email',
	file: 'fk'
};

const COLUMN_OF: Record<FieldType, ColumnDef['kind']> = {
	text: 'text',
	textarea: 'text',
	number: 'text',
	select: 'option',
	'multi-select': 'option',
	date: 'day',
	toggle: 'bool',
	url: 'link',
	email: 'text',
	file: 'fk'
};

/**
 * The id a built-in field has in a stored definition: its API field, or for a key inside one of
 * the API's JSON fields (an asset's objectives, a control's costs) the dotted path to that key.
 */
export function schemaIdOf(field: FieldDef): string {
	return field.path ? field.path.join('.') : field.name;
}

/** The type of a built-in field, as the customizer shows it. */
export function typeOfKind(field: FieldDef): FieldType | 'link' {
	switch (field.kind) {
		case 'textarea':
			return 'textarea';
		case 'number':
			return 'number';
		case 'select':
			return 'select';
		case 'm2m':
		case 'codenames':
		case 'multiselect':
			return 'multi-select';
		case 'fk':
			return 'link';
		case 'checkbox':
			return 'toggle';
		case 'date':
			return 'date';
		case 'email':
			return 'email';
		case 'url':
			return 'url';
		default:
			return 'text';
	}
}

function customField(f: SchemaField): FieldDef {
	const type = f.type ?? 'text';
	return {
		name: `${CUSTOM_PREFIX}${f.fieldId}`,
		label: () => f.label || f.fieldId,
		kind: KIND_OF[type],
		required: Boolean(f.required),
		hint: f.helpText ? () => f.helpText ?? '' : undefined,
		placeholder: f.placeholder || undefined,
		options: f.options,
		rule: f.validationRule,
		custom: { id: f.fieldId, type },
		// A file field links to an evidence; the upload itself stays in Evidence.
		target: type === 'file' ? 'evidences' : undefined,
		nullable: type === 'file' || undefined,
		maxLength: type === 'text' ? 1000 : type === 'textarea' ? 10000 : undefined
	};
}

function overridden(field: FieldDef, f: SchemaField): FieldDef {
	return {
		...field,
		label: f.label ? () => f.label ?? '' : field.label,
		hint: f.helpText ? () => f.helpText ?? '' : field.hint,
		placeholder: f.placeholder || field.placeholder,
		required: field.required || Boolean(f.required),
		rule: f.validationRule ?? field.rule
	};
}

/**
 * The registry entry with the definition applied. Fields the definition does not list keep their
 * place first, in the code's order; the customizer always saves every field, so in practice the
 * definition's order is the form's order.
 */
export function applySchema(def: ModelDef, schema: FormSchema | null | undefined): ModelDef {
	const list = schema?.definition.fields ?? [];
	if (!list.length) return def;
	const byId = new Map(def.fields.map((f) => [schemaIdOf(f), f]));
	const listed = new Set(list.filter((f) => f.builtin).map((f) => f.fieldId));
	const fields: FieldDef[] = def.fields.filter((f) => !listed.has(schemaIdOf(f)));
	const relabel = new Map<string, string>();
	const custom: SchemaField[] = [];
	for (const f of list) {
		if (f.builtin) {
			const base = byId.get(f.fieldId);
			if (!base) continue;
			if (f.label) relabel.set(base.name, f.label);
			if (f.archived && !base.required) continue;
			fields.push(overridden(base, f));
		} else {
			custom.push(f);
			if (!f.archived) fields.push(customField(f));
		}
	}
	const label = (c: ColumnDef): ColumnDef => {
		const text = relabel.get(c.field);
		return text ? { ...c, label: () => text } : c;
	};
	const customColumns: ColumnDef[] = custom.map((f) => ({
		field: `custom_fields.${f.fieldId}`,
		label: () => (f.archived ? m.fs_archived_label({ label: f.label || f.fieldId }) : f.label || f.fieldId),
		kind: COLUMN_OF[f.type ?? 'text'],
		options: f.options
	}));
	return {
		...def,
		fields,
		columns: def.columns.map(label),
		detail: [...def.detail.map(label), ...customColumns],
		schemaVersion: `${schema?.module}:${schema?.version}`
	};
}

/** The custom field a form input belongs to, if any. */
export function customIdOf(name: string): string | null {
	return name.startsWith(CUSTOM_PREFIX) ? name.slice(CUSTOM_PREFIX.length) : null;
}

/** A URL-safe field id from a label: "Vendor contact" → vendor_contact. */
export function idFromLabel(label: string): string {
	const id = label
		.normalize('NFKD')
		.replace(/[\u0300-\u036f]/g, '')
		.toLowerCase()
		.replace(/[^a-z0-9]+/g, '_')
		.replace(/^_+|_+$/g, '')
		.replace(/^[^a-z]+/, '')
		.slice(0, 40);
	return id.length >= 2 ? id : `field_${id || 'x'}`;
}
