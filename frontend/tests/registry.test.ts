import { describe, expect, it } from 'vitest';
import { labelOf, REGISTRY, rowCan } from '../src/lib/utils/crud.ts';

/** Lists key their filters, columns and fields by name: a duplicate breaks the page at runtime. */
describe('registry keys', () => {
	for (const [key, def] of Object.entries(REGISTRY)) {
		it(`${key} has unique filters, columns, detail rows and fields`, () => {
			for (const names of [
				def.filters.map((f) => f.field),
				def.columns.map((c) => c.field),
				def.detail.map((c) => c.field),
				def.fields.map((f) => f.name)
			]) {
				expect(names.length).toBe(new Set(names).size);
			}
		});
	}
});

/** docs/12 Compliance · Assignments (OQ-25): a list across audits whose rows are managed on the audit. */
describe('assignments list', () => {
	const def = REGISTRY['requirement-assignments'];
	const row = { id: 'a1', folder: { id: 'd1' }, compliance_assessment: { id: 'c1', str: 'Q1' } };

	it('opens each row on its audit assignments page', () => {
		expect(def.openAt?.(row)).toBe('/compliance-assessments/c1/assignments');
	});

	it('has no Add, Edit or Delete, whatever the rights', () => {
		const all = { change_requirementassignment: ['d1'], delete_requirementassignment: ['d1'] };
		expect(def.noCreate).toBe(true);
		expect(rowCan(def, row, 'change', all)).toBe(false);
		expect(rowCan(def, row, 'delete', all)).toBe(false);
		expect(labelOf(def, row)).toBe('Q1');
	});
});
