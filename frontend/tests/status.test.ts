/** UI review 2026-12-23: list statuses carry a colour by meaning; people show by name. */
import { describe, expect, it } from 'vitest';
import { withoutEmails } from '../src/lib/utils/format.ts';
import { STATUS_TONE } from '../src/lib/utils/assignments.ts';
import { NEUTRAL_TONE, STATUS_TONES, statusTone } from '../src/lib/utils/status.ts';
import { RESULT_TONE } from '../src/lib/components/ResultBadge.svelte';

describe('status tone', () => {
	it('groups statuses by meaning', () => {
		expect(statusTone('active')).toContain('success');
		expect(statusTone('done')).toContain('success');
		expect(statusTone('in_progress')).toContain('info');
		expect(statusTone('on_hold')).toContain('warning');
		expect(statusTone('expired')).toContain('danger');
	});

	it('never borrows the severity scale, which is kept for risk (release 2)', () => {
		const severity = /\b(?:bg|text)-(?:low|medium|high|critical)-/;
		for (const tone of [
			...Object.values(STATUS_TONES),
			...Object.values(STATUS_TONE),
			...Object.values(RESULT_TONE)
		])
			expect(tone).not.toMatch(severity);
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
