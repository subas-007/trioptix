/** LG-22 — NEXT_SAFE and PROXY_OK (AT-FE-HOOKS / AT-FE-PROXY-CSRF, pure part). */
import { describe, expect, it } from 'vitest';
import { HOME, isNextSafe, isProxyAllowed, isProxyPathSafe, safeNext } from '../src/lib/utils/gates.ts';

describe('NEXT_SAFE', () => {
	it.each(['/perimeters', '/perimeters?folder=1', '/a/b#c', '/'])('accepts %s', (next) => {
		expect(isNextSafe(next)).toBe(true);
		expect(safeNext(next)).toBe(next);
	});

	it.each([
		null,
		undefined,
		'',
		'perimeters',
		'//evil.example',
		'/\\evil.example',
		'\\\\evil.example',
		'https://evil.example',
		'javascript:alert(1)',
		'/%2F%2Fevil.example',
		'/%5Cevil.example',
		'/\t/evil.example',
		'/%09/evil.example',
		'/%zz'
	])('rejects %s and falls back to HOME', (next) => {
		expect(isNextSafe(next)).toBe(false);
		expect(safeNext(next)).toBe(HOME);
	});

	it('HOME is the dashboard named by LG-22', () => {
		expect(HOME).toBe('/analytics');
	});
});

describe('PROXY_OK', () => {
	const app = 'https://localhost:8443';

	it.each(['GET', 'HEAD', 'OPTIONS', 'get'])('lets %s through without an Origin', (method) => {
		expect(isProxyAllowed(method, null, app)).toBe(true);
	});

	it.each(['POST', 'PUT', 'PATCH', 'DELETE'])('requires the app Origin for %s', (method) => {
		expect(isProxyAllowed(method, app, app)).toBe(true);
		expect(isProxyAllowed(method, null, app)).toBe(false);
		expect(isProxyAllowed(method, 'https://evil.example', app)).toBe(false);
		expect(isProxyAllowed(method, 'https://localhost:8443.evil.example', app)).toBe(false);
		expect(isProxyAllowed(method, 'null', app)).toBe(false);
	});
});

describe('proxy path', () => {
	it.each(['/perimeters/', '/iam/current-user/', '/folders/1/cascade-info/'])('accepts %s', (p) => {
		expect(isProxyPathSafe(p)).toBe(true);
	});
	it.each(['', 'perimeters', '//evil.example/', '/../admin/', '/a/%2e%2e/b', '/a\\b', '/a/%2F/b'])(
		'rejects %s',
		(p) => {
			expect(isProxyPathSafe(p)).toBe(false);
		}
	);
});
