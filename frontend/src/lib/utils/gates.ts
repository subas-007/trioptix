/** LG-22 — the BFF gates (Spec §4.1). Pure functions, unit-tested in tests/gates.test.ts. */

/** Where a rejected `next` lands. LG-22 names /analytics, the dashboard. */
export const HOME = '/analytics';

const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS']);

/** NEXT_SAFE = starts with "/" ∧ ¬starts with "//" ∧ ¬contains "\" ∧ no scheme. */
export function isNextSafe(next: string | null | undefined): next is string {
	if (!next) return false;
	if (!next.startsWith('/') || next.startsWith('//')) return false;
	if (next.includes('\\')) return false;
	// A scheme anywhere before the first "/"-segment ends, or an encoded one, is refused.
	let decoded: string;
	try {
		decoded = decodeURIComponent(next);
	} catch {
		return false;
	}
	if (decoded.startsWith('//') || decoded.includes('\\')) return false;
	if (/^\/*[a-z][a-z0-9+.-]*:/i.test(decoded)) return false;
	// Control characters (tab/newline) let browsers rewrite "/\t/evil.com" into "//evil.com".
	// eslint-disable-next-line no-control-regex
	if (/[\u0000-\u001f\u007f]/.test(decoded)) return false;
	return true;
}

export function safeNext(next: string | null | undefined): string {
	return isNextSafe(next) ? next : HOME;
}

/** PROXY_OK = method ∈ {GET, HEAD, OPTIONS} ∨ Origin = APP_ORIGIN. */
export function isProxyAllowed(method: string, origin: string | null, appOrigin: string): boolean {
	if (SAFE_METHODS.has(method.toUpperCase())) return true;
	return origin !== null && origin === appOrigin;
}

/** The path after /fe-api must stay inside the API: no traversal, no host switch. */
export function isProxyPathSafe(path: string): boolean {
	if (!path.startsWith('/') || path.startsWith('//')) return false;
	let decoded: string;
	try {
		decoded = decodeURIComponent(path);
	} catch {
		return false;
	}
	return !decoded.split('/').includes('..') && !decoded.includes('\\') && !decoded.includes('//');
}
