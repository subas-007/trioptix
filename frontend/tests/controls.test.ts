/** Applied controls (FR-CTL-01…05): registry entry, nested cost fields, display of computed values. */
import { describe, expect, it } from 'vitest';
import { REGISTRY, URL_MODELS } from '../src/lib/utils/crud.ts';
import { formatValue } from '../src/lib/utils/format.ts';
import { schemaFor, toFormValues, toPayload } from '../src/lib/utils/schema.ts';
import { gapSchema } from '../src/lib/utils/gap.ts';

const def = REGISTRY['applied-controls'];

describe('applied controls registry', () => {
	it('lists the §11.3 columns, with the ETA flagged when overdue', () => {
		expect(def.columns.map((c) => c.field)).toEqual([
			'ref_id',
			'name',
			'status',
			'priority',
			'owner',
			'eta',
			'category',
			'requirements_count'
		]);
		expect(def.columns.find((c) => c.field === 'eta')?.danger?.field).toBe('is_overdue');
		expect(def.filters.map((f) => f.field)).toContain('quadrant');
		expect(def.duplicate).toBe(true);
		expect(def.related?.[0]).toMatchObject({
			endpoint: 'requirement-assessments',
			param: 'applied_controls'
		});
	});

	it('sends cost as one JSON object and clears it on edit', () => {
		const create = toPayload(def, 'create', { name: 'MFA', folder: 'd1', cost_build: 1200, cost_run: '' });
		expect(create.cost).toEqual({ build: 1200 });
		expect('cost_build' in create).toBe(false);
		expect('cost' in toPayload(def, 'create', { name: 'MFA', folder: 'd1' })).toBe(false);
		expect(toPayload(def, 'edit', { name: 'MFA', folder: 'd1' }).cost).toBeNull();
		const { values } = toFormValues(def, {
			id: '1',
			name: 'MFA',
			folder: { id: 'd1', str: 'Corp' },
			cost: { build: 5, run: 7 }
		});
		expect([values.cost_build, values.cost_run]).toEqual([5, 7]);
	});

	it('accepts a name or none (prefilled from the reference control by the API)', () => {
		const schema = schemaFor(def, 'create');
		expect(schema.safeParse({ folder: 'd1' }).success).toBe(true);
		expect(schema.safeParse({ name: 'x'.repeat(201), folder: 'd1' }).success).toBe(false);
	});

	it('formats cost and integer choices', () => {
		const cost = def.detail.find((c) => c.field === 'cost')!;
		expect(formatValue(cost, { build: 1200, run: 30 })).toContain('1,200');
		expect(formatValue(cost, null)).toBe('—');
		const priority = def.columns.find((c) => c.field === 'priority')!;
		const choices = { 'applied-controls/priority': [{ value: 1 as unknown as string, label: 'P1' }] };
		expect(formatValue(priority, 1, choices)).toBe('P1');
	});
});

describe('gap form (§7.10)', () => {
	it('needs a name and accepts optional eta and priority', () => {
		expect(gapSchema.safeParse({ name: '' }).success).toBe(false);
		expect(gapSchema.safeParse({ name: 'Policy', eta: '2027-01-31', priority: '2' }).success).toBe(true);
		expect(gapSchema.safeParse({ name: 'Policy', eta: '31/01/2027' }).success).toBe(false);
	});
});

describe('integer and blank choices on edit', () => {
	it('holds integer choices as text and clears them as the API expects', () => {
		const { values } = toFormValues(def, {
			id: '1',
			name: 'MFA',
			folder: { id: 'd1', str: 'Corp' },
			priority: 1,
			control_impact: null,
			effort: 'S'
		});
		expect([values.priority, values.control_impact, values.effort]).toEqual(['1', '', 'S']);
		const cleared = toPayload(def, 'edit', {
			name: 'MFA',
			folder: 'd1',
			status: 'to_do',
			priority: '',
			effort: ''
		});
		expect(cleared.priority).toBeNull();
		expect(cleared.effort).toBe('');
		expect('priority' in toPayload(def, 'create', { name: 'MFA', folder: 'd1', priority: '' })).toBe(false);
	});
});

describe('policies (R2-6)', () => {
	const policies = REGISTRY.policies;
	it('are applied controls of category policy, without a category to choose', () => {
		expect(policies.endpoint).toBe('applied-controls');
		expect(policies.fixed).toEqual({ category: 'policy' });
		expect(policies.fields.some((f) => f.name === 'category')).toBe(false);
		expect(policies.columns.some((c) => c.field === 'category')).toBe(false);
		expect(policies.filters.some((f) => f.field === 'category')).toBe(false);
	});
});

describe('registry models', () => {
	it('names each model once outside filtered views (lists keyed by model, e.g. the audit log)', () => {
		const models = URL_MODELS.filter((u) => !REGISTRY[u].fixed).map((u) => REGISTRY[u].model);
		expect(models.filter((m, i) => models.indexOf(m) !== i)).toEqual([]);
	});
});
