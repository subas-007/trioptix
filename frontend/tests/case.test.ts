import { describe, expect, it } from 'vitest';
import { asLabel, inSentence } from '#lib/utils/case.ts';

describe('model name case', () => {
	it('starts a label with a capital', () => {
		expect(asLabel('asset')).toBe('Asset');
		expect(asLabel('risk assessment')).toBe('Risk assessment');
		expect(asLabel('Vendor')).toBe('Vendor');
	});

	it('starts a name inside a sentence lowercase, but keeps an acronym', () => {
		expect(inSentence('Team')).toBe('team');
		expect(inSentence('asset')).toBe('asset');
		expect(inSentence('EBIOS RM study')).toBe('EBIOS RM study');
		expect(inSentence('')).toBe('');
	});
});
