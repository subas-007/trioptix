/** Release 2, request 2: a module's form definition laid over the registry. */
import { describe, expect, it } from 'vitest';
import { getModel } from '../src/lib/utils/crud.ts';
import { buildRows, moveRow, toDefinition } from '../src/lib/utils/customizer.ts';
import { applySchema, idFromLabel, schemaIdOf, type FormSchema } from '../src/lib/utils/formSchema.ts';
import { schemaFor, toFormValues, toPayload } from '../src/lib/utils/schema.ts';

const assets = getModel('assets')!;

function schema(fields: FormSchema['definition']['fields'], version = 1): FormSchema {
	return { module: 'assets', definition: { fields }, version, can_change: true };
}

const custom = schema([
	{ fieldId: 'description', builtin: true, label: 'Summary', required: true, helpText: 'One line.' },
	{ fieldId: 'reference_link', builtin: true, archived: true },
	{
		fieldId: 'hostname',
		label: 'Host name',
		type: 'text',
		required: true,
		validationRule: { regex: '[a-z.]+' }
	},
	{ fieldId: 'cvss', label: 'CVSS', type: 'number', validationRule: { min: 0, max: 10 } },
	{
		fieldId: 'tags',
		label: 'Tags',
		type: 'multi-select',
		options: [
			{ value: 'a', label: 'A' },
			{ value: 'b', label: 'B' }
		]
	},
	{ fieldId: 'old', label: 'Old', type: 'text', archived: true }
]);

describe('applySchema', () => {
	const def = applySchema(assets, custom);

	it('relabels, requires, hides and adds fields', () => {
		const names = def.fields.map((f) => f.name);
		expect(names).not.toContain('reference_link');
		expect(names).not.toContain('cf__old');
		expect(names.slice(-3)).toEqual(['cf__hostname', 'cf__cvss', 'cf__tags']);
		const description = def.fields.find((f) => f.name === 'description')!;
		expect(description.label()).toBe('Summary');
		expect(description.required).toBe(true);
		expect(description.hint?.()).toBe('One line.');
		expect(def.fields.find((f) => f.name === 'cf__tags')!.kind).toBe('multiselect');
	});

	it('shows custom values, archived ones too, on the detail page', () => {
		const fields = def.detail.map((c) => c.field);
		expect(fields).toContain('custom_fields.hostname');
		expect(def.detail.find((c) => c.field === 'custom_fields.old')!.label()).toBe('Old (archived)');
	});

	it('keys a field inside a JSON field by its path, as the API stores it', () => {
		const privacy = assets.fields.find((f) => f.name === 'obj_privacy')!;
		expect(schemaIdOf(privacy)).toBe('security_objectives.privacy');
		expect(schemaIdOf(assets.fields.find((f) => f.name === 'description')!)).toBe('description');
		const def = applySchema(
			assets,
			schema([
				{ fieldId: 'security_objectives.privacy', builtin: true, label: 'Personal data', required: true },
				{ fieldId: 'disaster_recovery_objectives.rpo', builtin: true, archived: true }
			])
		);
		const field = def.fields.find((f) => f.name === 'obj_privacy');
		expect(field?.label()).toBe('Personal data');
		expect(field?.required).toBe(true);
		expect(def.fields.some((f) => f.name === 'dro_rpo')).toBe(false);
	});

	it('leaves the registry alone without a definition', () => {
		expect(applySchema(assets, null)).toBe(assets);
		expect(applySchema(assets, schema([]))).toBe(assets);
	});

	it('validates with the rules, per version', () => {
		const zod = schemaFor(def, 'create');
		const base = {
			name: 'CRM',
			type: 'PR',
			folder: '00000000-0000-0000-0000-000000000000',
			description: 'x'
		};
		expect(zod.safeParse({ ...base, cf__hostname: 'CRM!' }).success).toBe(false);
		expect(zod.safeParse({ ...base, cf__hostname: 'crm.local', cf__cvss: 11 }).success).toBe(false);
		expect(zod.safeParse({ ...base, cf__hostname: 'crm.local', cf__cvss: 7.5 }).success).toBe(true);
		expect(schemaFor(applySchema(assets, { ...custom, version: 2 }), 'create')).not.toBe(zod);
	});

	it('sends custom values together and clears emptied ones on edit', () => {
		const values = { name: 'CRM', cf__hostname: 'crm', cf__cvss: undefined, cf__tags: ['a'] };
		expect(toPayload(def, 'create', values).custom_fields).toEqual({ hostname: 'crm', tags: ['a'] });
		expect(toPayload(def, 'edit', values).custom_fields).toEqual({
			hostname: 'crm',
			cvss: null,
			tags: ['a']
		});
		const { values: form } = toFormValues(def, {
			id: '1',
			name: 'CRM',
			custom_fields: { hostname: 'h', cvss: 3, tags: ['b'] }
		});
		expect(form.cf__hostname).toBe('h');
		expect(form.cf__cvss).toBe(3);
		expect(form.cf__tags).toEqual(['b']);
	});
});

describe('customizer', () => {
	const builtins = [
		{ name: 'name', label: 'Name', type: 'text' as const, platformRequired: true, hint: '' },
		{
			name: 'description',
			label: 'Description',
			type: 'textarea' as const,
			platformRequired: false,
			hint: ''
		}
	];

	it('round-trips a definition', () => {
		const rows = buildRows(builtins, [
			{ fieldId: 'description', builtin: true, label: 'Summary' },
			{ fieldId: 'team', label: 'Team', type: 'select', options: [{ value: 'ops', label: 'Ops' }] }
		]);
		expect(rows.map((r) => r.fieldId)).toEqual(['name', 'description', 'team']);
		const def = toDefinition(moveRow(rows, 2, 0));
		expect(def.fields.map((f) => f.fieldId)).toEqual(['team', 'name', 'description']);
		expect(def.fields[2]).toEqual({ fieldId: 'description', builtin: true, label: 'Summary' });
		// The platform's required field can be neither made optional nor hidden.
		const name = { ...rows[0]!, archived: true, required: false };
		expect(toDefinition([name]).fields[0]).toEqual({ fieldId: 'name', builtin: true });
	});

	it('makes ids from labels', () => {
		expect(idFromLabel('Vendor contact')).toBe('vendor_contact');
		expect(idFromLabel('Résumé 2')).toBe('resume_2');
		expect(idFromLabel('9 lives')).toBe('lives');
		expect(idFromLabel('!')).toBe('field_x');
	});
});
