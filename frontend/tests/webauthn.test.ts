/** R3-1: base64url both ways, as the API and the browser exchange WebAuthn data. */
import { describe, expect, it } from 'vitest';
import { fromB64url, toB64url } from '../src/lib/utils/webauthn.ts';

describe('base64url', () => {
	it('round-trips any bytes, without padding or + and /', () => {
		const bytes = new Uint8Array([0, 255, 251, 239, 190, 62, 63, 1, 2]);
		const text = toB64url(bytes);
		expect(text).not.toMatch(/[+/=]/);
		expect(new Uint8Array(fromB64url(text))).toEqual(bytes);
	});

	it('reads what the server writes', () => {
		expect(new TextDecoder().decode(fromB64url('aGVsbG8gd29ybGQ'))).toBe('hello world');
		expect(toB64url(new TextEncoder().encode('hello world'))).toBe('aGVsbG8gd29ybGQ');
	});

	it('handles a view into a larger buffer and nothing at all', () => {
		const big = new Uint8Array([9, 9, 1, 2, 3, 9]);
		expect(toB64url(big.subarray(2, 5))).toBe(toB64url(new Uint8Array([1, 2, 3])));
		expect(toB64url(null)).toBe('');
	});
});
