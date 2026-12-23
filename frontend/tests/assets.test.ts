import { describe, expect, it } from 'vitest';
import { REGISTRY } from '../src/lib/utils/crud.ts';
import { formatValue, valueAt } from '../src/lib/utils/format.ts';
import { toFormValues, toPayload } from '../src/lib/utils/schema.ts';

const assets = REGISTRY.assets;

describe('asset form', () => {
	it('sends objectives and recovery objectives in their stored shape, hours as seconds', () => {
		const payload = toPayload(assets, 'create', {
			name: 'CRM',
			type: 'PR',
			obj_confidentiality: '3',
			obj_integrity: '',
			dro_rpo: 4,
			dro_rto: 8,
			parent_assets: []
		});
		expect(payload.security_objectives).toEqual({
			objectives: { confidentiality: { value: 3, is_enabled: true } }
		});
		expect(payload.disaster_recovery_objectives).toEqual({
			objectives: { rpo: { value: 14400 }, rto: { value: 28800 } }
		});
	});

	it('leaves out objectives of a supporting asset and clears them on edit', () => {
		const data = { name: 'DB', type: 'SP', obj_confidentiality: '3', parent_assets: ['a'] };
		expect(toPayload(assets, 'create', data).security_objectives).toBeUndefined();
		expect(toPayload(assets, 'edit', data).security_objectives).toEqual({});
		expect(toPayload(assets, 'edit', data).parent_assets).toEqual(['a']);
	});

	it('clears the parents of an asset turned primary', () => {
		const payload = toPayload(assets, 'edit', { name: 'DB', type: 'PR', parent_assets: ['a'] });
		expect(payload.parent_assets).toEqual([]);
	});

	it('reads stored objectives back into the form', () => {
		const { values } = toFormValues(assets, {
			id: 'x',
			name: 'CRM',
			type: 'PR',
			security_objectives: { objectives: { availability: { value: 2, is_enabled: true } } },
			disaster_recovery_objectives: { objectives: { mtd: { value: 7200 } } }
		});
		expect(values.obj_availability).toBe('2');
		expect(values.dro_mtd).toBe(2);
	});
});

describe('vulnerability references', () => {
	it('travel as JSON and come back as a list', () => {
		const def = REGISTRY.vulnerabilities;
		const refs = [{ ref_id: 'CVE-2026-1', reference_link: '', is_cve: true, is_kev: false }];
		const { values } = toFormValues(def, { id: 'v', name: 'V', references: refs });
		expect(values.references).toBe(JSON.stringify(refs));
		expect(toPayload(def, 'edit', { name: 'V', references: values.references }).references).toEqual(refs);
		expect(toPayload(def, 'create', { name: 'V', references: '[]' }).references).toBeUndefined();
	});
});

describe('display', () => {
	it('reads dotted fields and shows a level by name', () => {
		const row = { risk_levels: { current: { id: 2, name: 'High', levels_count: 4 } } };
		const col = REGISTRY['risk-scenarios'].columns.find((c) => c.field === 'risk_levels.current')!;
		expect(formatValue(col, valueAt(row, col.field))).toBe('High');
		expect(formatValue(col, null)).toBe('Not rated');
	});

	it('labels objectives in the display scale', () => {
		const col = assets.detail.find((c) => c.kind === 'objectives')!;
		const scale = { [col.choices!]: [{ value: '3', label: 'high' }] };
		expect(formatValue(col, { confidentiality: 3 }, scale)).toBe('Confidentiality: high');
	});
});
