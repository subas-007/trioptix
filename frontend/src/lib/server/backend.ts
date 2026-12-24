/** Server-side client for the Django API. The token never leaves the server (Spec §4.1). */
import { PUBLIC_BACKEND_API_URL } from '$app/env/private';
import type { Cookies, RequestEvent } from '@sveltejs/kit';
import type { ApiErrors } from '#lib/types.ts';

export const TOKEN_COOKIE = 'token';
export const THEME_COOKIE = 'theme';

/** A request to the API (it gets the visitor's address in hooks.server.ts). */
export function isApiRequest(url: string): boolean {
	return url === PUBLIC_BACKEND_API_URL || url.startsWith(`${PUBLIC_BACKEND_API_URL}/`);
}

export function apiUrl(path: string): string {
	return `${PUBLIC_BACKEND_API_URL}${path.startsWith('/') ? path : `/${path}`}`;
}

export interface BackendInit extends Omit<RequestInit, 'body'> {
	json?: unknown;
	body?: RequestInit['body'];
}

/** Calls the API with the caller's token and language. `fetchFn` is event.fetch where one exists. */
export async function backend(
	token: string | null,
	path: string,
	init: BackendInit = {},
	fetchFn: typeof fetch = fetch,
	lang?: string
): Promise<Response> {
	const headers = new Headers(init.headers);
	headers.set('Accept', 'application/json');
	if (token) headers.set('Authorization', `Token ${token}`);
	if (lang) headers.set('Accept-Language', lang);
	let body = init.body;
	if (init.json !== undefined) {
		headers.set('Content-Type', 'application/json');
		body = JSON.stringify(init.json);
	}
	const { json: _json, ...rest } = init;
	void _json;
	return fetchFn(apiUrl(path), { ...rest, headers, body });
}

/** `backend` bound to a request: its token, language and fetch. */
export function api(event: RequestEvent, path: string, init: BackendInit = {}): Promise<Response> {
	return backend(event.locals.token, path, init, event.fetch, event.cookies.get('PARAGLIDE_LOCALE'));
}

export async function readJson<T>(res: Response): Promise<T | null> {
	const text = await res.text();
	if (!text) return null;
	try {
		return JSON.parse(text) as T;
	} catch {
		return null;
	}
}

/** DRF errors → `{fieldErrors, formErrors}` for superforms / ErrorBanner. */
export function splitErrors(body: ApiErrors | null): {
	fieldErrors: Record<string, string[]>;
	formErrors: string[];
} {
	const fieldErrors: Record<string, string[]> = {};
	const formErrors: string[] = [];
	if (!body || typeof body !== 'object') return { fieldErrors, formErrors };
	for (const [key, value] of Object.entries(body)) {
		const messages = (Array.isArray(value) ? value : [value]).map((v) =>
			typeof v === 'string' ? v : JSON.stringify(v)
		);
		if (key === 'non_field_errors' || key === 'detail') formErrors.push(...messages);
		else fieldErrors[key] = messages;
	}
	return { fieldErrors, formErrors };
}

export function setTokenCookie(cookies: Cookies, token: string, expiry: string | null, secure: boolean) {
	const maxAge = expiry
		? Math.max(60, Math.floor((new Date(expiry).getTime() - Date.now()) / 1000))
		: undefined;
	cookies.set(TOKEN_COOKIE, token, { path: '/', httpOnly: true, sameSite: 'lax', secure, maxAge });
}
