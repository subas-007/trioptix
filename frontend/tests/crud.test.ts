/** The registry: every resource is complete, schemas validate, payloads follow the API's rules. */
import { describe, expect, it } from 'vitest';
import { REGISTRY, URL_MODELS, formFields, getModel, labelOf, rowCan } from '../src/lib/utils/crud.ts';
import { schemaFor, toFormValues, toPayload } from '../src/lib/utils/schema.ts';

describe('registry', () => {
	it.each(URL_MODELS)('%s is complete', (key) => {
		const def = REGISTRY[key];
		expect(def.urlModel).toBe(key);
		expect(def.columns.length).toBeGreaterThan(0);
		// Library-only resources (frameworks, risk matrices) have no form: nothing is created in the UI.
		if (def.noCreate) expect(def.fields).toEqual([]);
		else expect(def.fields.length).toBeGreaterThan(0);
		for (const f of def.fields) {
			if (f.kind === 'fk' || f.kind === 'm2m') expect(getModel(f.target ?? '')).not.toBeNull();
		}
		expect(typeof def.singular()).toBe('string');
	});

	it('keeps library objects read-only and names referential objects like the API', () => {
		const rc = REGISTRY['reference-controls'];
		const perms = { change_referencecontrol: ['acme'], delete_referencecontrol: ['acme'] };
		const local = { id: '1', ref_id: 'RC-1', name: 'Badge audit', folder: { id: 'acme' }, library: null };
		const loaded = { ...local, library: { id: 'lib', str: 'Demo' } };
		expect(rowCan(rc, local, 'change', perms)).toBe(true);
		expect(rowCan(rc, loaded, 'change', perms)).toBe(false);
		expect(rowCan(rc, loaded, 'delete', perms)).toBe(false);
		expect(labelOf(rc, local)).toBe('RC-1 - Badge audit');
		expect(labelOf(rc, { name: 'No ref' })).toBe('No ref');
		expect(REGISTRY.frameworks.noCreate && REGISTRY['risk-matrices'].noCreate).toBe(true);
		expect(rc.noCreate).toBeUndefined();
		expect(rc.fields.find((f) => f.name === 'folder')?.optionsQuery).toBe('content_type=DO');
	});

	it('rejects unknown models', () => {
		expect(getModel('settings')).toBeNull();
		expect(getModel('__proto__')).toBeNull();
	});
});

describe('schemas', () => {
	const perimeters = REGISTRY.perimeters;

	it('requires the required fields', () => {
		const r = schemaFor(perimeters, 'create').safeParse({ name: '', folder: '' });
		expect(r.success).toBe(false);
		const fields = r.error?.issues.map((i) => i.path[0]);
		expect(fields).toContain('name');
		expect(fields).toContain('folder');
	});

	it('accepts a minimal perimeter', () => {
		const r = schemaFor(perimeters, 'create').safeParse({ name: 'Office', folder: 'f1' });
		expect(r.success).toBe(true);
		expect(r.data?.filtering_labels).toEqual([]);
	});

	it('enforces the label pattern length', () => {
		const r = schemaFor(REGISTRY['filtering-labels'], 'create').safeParse({ label: 'x'.repeat(37) });
		expect(r.success).toBe(false);
	});

	it('user password is create-only and optional, but 12+ when given', () => {
		expect(formFields(REGISTRY.users, 'edit').map((f) => f.name)).not.toContain('password');
		const s = schemaFor(REGISTRY.users, 'create');
		expect(s.safeParse({ email: 'a@b.co', password: '' }).success).toBe(true);
		expect(s.safeParse({ email: 'a@b.co', password: 'short' }).success).toBe(false);
	});
});

describe('payloads', () => {
	it('round-trips refs to ids and keeps their labels', () => {
		const obj = {
			id: 'p1',
			name: 'Office',
			ref_id: 'PER-1',
			description: '',
			folder: { id: 'f1', str: 'Acme' },
			lc_status: 'in_design',
			filtering_labels: [{ id: 'l1', str: 'critical' }]
		};
		const { values, refs } = toFormValues(REGISTRY.perimeters, obj);
		expect(values.folder).toBe('f1');
		expect(values.filtering_labels).toEqual(['l1']);
		expect(refs).toEqual({ f1: 'Acme', l1: 'critical' });
	});

	it('leaves empty optional values out on create', () => {
		const p = toPayload(REGISTRY.perimeters, 'create', {
			name: 'A',
			folder: 'f1',
			ref_id: '',
			lc_status: ''
		});
		expect(p).toEqual({ name: 'A', folder: 'f1' });
	});

	it('clears text on edit and nulls a nullable FK', () => {
		expect(
			toPayload(REGISTRY.perimeters, 'edit', { name: 'A', description: '', folder: 'f1' }).description
		).toBe('');
		const ra = toPayload(REGISTRY['role-assignments'], 'edit', { role: 'r', user: '', user_group: 'g' });
		expect(ra.user).toBeNull();
		expect(ra.user_group).toBe('g');
	});
});

describe('row rights (LG-23)', () => {
	const perms = { change_perimeter: ['f1'], delete_folder: ['f2'], change_user: ['root'] };

	it('checks the row folder', () => {
		expect(rowCan(REGISTRY.perimeters, { id: 'p', folder: { id: 'f1' } }, 'change', perms)).toBe(true);
		expect(rowCan(REGISTRY.perimeters, { id: 'p', folder: { id: 'f9' } }, 'change', perms)).toBe(false);
		expect(rowCan(REGISTRY.perimeters, { id: 'p', folder: { id: 'f1' } }, 'delete', perms)).toBe(false);
	});

	it('a domain is its own scope', () => {
		expect(rowCan(REGISTRY.folders, { id: 'f2' }, 'delete', perms)).toBe(true);
		expect(rowCan(REGISTRY.folders, { id: 'f1' }, 'delete', perms)).toBe(false);
	});

	it('root-scoped rows need the permission anywhere; builtin rows never', () => {
		expect(rowCan(REGISTRY.users, { id: 'u' }, 'change', perms)).toBe(true);
		expect(
			rowCan(REGISTRY['user-groups'], { id: 'g', builtin: true, folder: { id: 'f1' } }, 'change', {
				change_usergroup: ['f1']
			})
		).toBe(false);
	});

	it('labels follow the API __str__', () => {
		expect(labelOf(REGISTRY.users, { email: 'a@b.co', first_name: 'Ada', last_name: 'L' })).toBe(
			'Ada L <a@b.co>'
		);
		expect(labelOf(REGISTRY.users, { email: 'a@b.co', first_name: '', last_name: '' })).toBe('a@b.co');
		expect(labelOf(REGISTRY['role-assignments'], { id: 'x', role: { id: 'r', str: 'Analyst' } })).toBe(
			'Analyst'
		);
	});
});
