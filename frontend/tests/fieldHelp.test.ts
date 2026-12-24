/** Release 2, request 3: what Field Help says each field expects. */
import { describe, expect, it } from 'vitest';
import { fieldGuide } from '../src/lib/utils/fieldHelp.ts';

describe('fieldGuide', () => {
	it('names the type and format', () => {
		expect(fieldGuide({ name: 'eta', kind: 'date' })).toMatchObject({ badge: 'Date', format: 'YYYY-MM-DD' });
		expect(fieldGuide({ name: 'contact', kind: 'email' }).example).toBe('name@example.com');
		expect(fieldGuide({ name: 'name', kind: 'text', required: true, maxLength: 200 }).rules).toEqual([
			'Required',
			'Up to 200 characters'
		]);
	});

	it('recognises CVSS scores, IP ranges and CVE references', () => {
		expect(
			fieldGuide({ name: 'cf__x', kind: 'number', custom: { id: 'cvss_score', type: 'number' } }).badge
		).toBe('CVSS 0.0–10.0');
		expect(fieldGuide({ name: 'cf__x', kind: 'text', custom: { id: 'source_ip', type: 'text' } }).badge).toBe(
			'IPv4 / CIDR'
		);
		expect(fieldGuide({ name: 'references', kind: 'references' }).format).toBe('CVE-YYYY-NNNN');
	});

	it('states ranges, counts and patterns before Save', () => {
		expect(fieldGuide({ name: 'n', kind: 'number', rule: { min: 0, max: 10 } }).badge).toBe('Number 0–10');
		expect(fieldGuide({ name: 't', kind: 'multiselect', rule: { max: 3 } }).rules).toEqual([
			'Up to 3 choices'
		]);
		expect(
			fieldGuide({ name: 'c', kind: 'text', rule: { regex: '[A-Z]+-\\d+', message: 'Like ABC-1' } }).rules
		).toEqual(['Like ABC-1']);
		expect(fieldGuide({ name: 'c', kind: 'text', placeholder: 'ABC-1' }).example).toBe('ABC-1');
	});
});
