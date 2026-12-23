/** UI review 2026-12-23: list statuses carry a colour by meaning; people show by name. */
import { describe, expect, it } from 'vitest';
import { withoutEmails } from '../src/lib/utils/format.ts';
import { NEUTRAL_TONE, statusTone } from '../src/lib/utils/status.ts';

describe('status tone', () => {
	it('groups statuses by meaning', () => {
		expect(statusTone('active')).toContain('low');
		expect(statusTone('done')).toContain('low');
		expect(statusTone('in_progress')).toContain('primary');
		expect(statusTone('on_hold')).toContain('medium');
		expect(statusTone('expired')).toContain('critical');
	});

	it('is grey for not started, retired and unknown values', () => {
		for (const v of ['to_do', 'planned', 'draft', 'deprecated', '--', 'whatever', null, 3])
			expect(statusTone(v)).toBe(NEUTRAL_TONE);
	});
});

describe('withoutEmails', () => {
	it('keeps names and drops the addresses', () => {
		expect(withoutEmails('Max Manager <manager@demo.local>, Ana <ana@corp.test>')).toBe('Max Manager, Ana');
		expect(withoutEmails('Corp IT')).toBe('Corp IT');
		expect(withoutEmails('a <b> c')).toBe('a <b> c');
	});
});
