/** Audit screens (WBS 2.5): registry entry, date and percent display, requirement form rules. */
import { describe, expect, it } from 'vitest';
import { formFields, getModel } from '../src/lib/utils/crud.ts';
import { formatDay, formatPercent, formatScore } from '../src/lib/utils/format.ts';
import { schemaFor, toPayload } from '../src/lib/utils/schema.ts';
import { requirementSchema } from '../src/routes/(app)/requirement-assessments/[id]/schema.ts';

const audits = getModel('compliance-assessments')!;

describe('audit registry', () => {
	it('keeps the framework and baseline to creation (framework immutable, UAT-CMP-04)', () => {
		const create = formFields(audits, 'create').map((f) => f.name);
		const edit = formFields(audits, 'edit').map((f) => f.name);
		expect(create).toEqual(expect.arrayContaining(['perimeter', 'framework', 'baseline', 'due_date']));
		expect(edit).not.toContain('framework');
		expect(edit).not.toContain('baseline');
	});

	it('checks dates as YYYY-MM-DD and clears them on edit with null', () => {
		const schema = schemaFor(audits, 'create');
		const base = { name: 'Q1', perimeter: 'p', framework: 'f' };
		expect(schema.safeParse({ ...base, due_date: '2027-03-31' }).success).toBe(true);
		expect(schema.safeParse({ ...base, due_date: '' }).success).toBe(true);
		expect(schema.safeParse({ ...base, due_date: '31/03/2027' }).success).toBe(false);
		expect(toPayload(audits, 'edit', { name: 'Q1', perimeter: 'p', due_date: '' }).due_date).toBeNull();
		expect(toPayload(audits, 'create', { name: 'Q1', perimeter: 'p', due_date: '' })).not.toHaveProperty(
			'due_date'
		);
	});
});

describe('display', () => {
	it('shows a date-only value without shifting it by time zone', () => {
		expect(formatDay('2027-03-31')).toContain('31');
		expect(formatDay('2027-01-01')).toContain('2027');
		expect(formatDay(null)).toBe('—');
		expect(formatDay('soon')).toBe('—');
	});

	it('shows percentages and scores, and none for null', () => {
		expect(formatPercent(80)).toMatch(/80\s?%/);
		expect(formatPercent(null)).toBe('—');
		expect(formatScore(60)).toBe('60.0');
		expect(formatScore(null)).toBe('—');
	});
});

describe('requirement form (LG-12)', () => {
	const valid = {
		result: 'compliant',
		status: 'done',
		is_scored: false,
		score: null,
		observation: '',
		review_state: '',
		review_observation: ''
	};

	it('asks for a justification when the result is not applicable', () => {
		const parsed = requirementSchema.safeParse({ ...valid, result: 'not_applicable', observation: '  ' });
		expect(parsed.success).toBe(false);
		expect(parsed.error?.issues[0]?.path).toEqual(['observation']);
		expect(
			requirementSchema.safeParse({ ...valid, result: 'not_applicable', observation: 'No cloud' }).success
		).toBe(true);
	});

	it('asks for a score once scoring is on', () => {
		expect(requirementSchema.safeParse({ ...valid, is_scored: true }).success).toBe(false);
		expect(requirementSchema.safeParse({ ...valid, is_scored: true, score: 80 }).success).toBe(true);
	});
});
