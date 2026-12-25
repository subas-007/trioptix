/** BFF hooks (Spec §4.1, AT-FE-HOOKS): locale, the session from the httpOnly token, route guard. */
import { redirect } from '@sveltejs/kit';
import { sequence, type Handle, type HandleFetch } from '@sveltejs/kit/hooks';

import { paraglideMiddleware } from '#lib/paraglide/server.js';
import { backend, isApiRequest, readJson, THEME_COOKIE, TOKEN_COOKIE } from '#lib/server/backend.ts';
import type { CurrentUser, Theme } from '#lib/types.ts';

const THEMES = new Set<Theme>(['light', 'dark', 'system']);

const i18n: Handle = ({ event, resolve }) =>
	// No URL-based locale strategy, so the request is passed on unchanged (event.request is read-only).
	paraglideMiddleware(event.request, ({ locale }) => {
		return resolve(event, {
			transformPageChunk: ({ html }) => html.replace('%paraglide.lang%', locale)
		});
	});

export const session: Handle = async ({ event, resolve }) => {
	const token = event.cookies.get(TOKEN_COOKIE) ?? null;
	event.locals.token = token;
	event.locals.user = null;
	// The API could not be asked who this is (down, or a 5xx). Not the same as signed out.
	event.locals.unreachable = false;

	if (token) {
		try {
			const res = await backend(token, '/iam/current-user/', {}, fetch);
			if (res.ok) {
				event.locals.user = await readJson<CurrentUser>(res);
			} else if (res.status === 401) {
				event.cookies.delete(TOKEN_COOKIE, { path: '/' });
				event.locals.token = null;
			} else if (res.status >= 500) {
				event.locals.unreachable = true;
			}
		} catch {
			event.locals.unreachable = true;
		}
	}

	const cookieTheme = event.cookies.get(THEME_COOKIE) as Theme | undefined;
	const theme =
		cookieTheme && THEMES.has(cookieTheme) ? cookieTheme : (event.locals.user?.preferences.theme ?? 'system');
	event.locals.theme = theme;

	const routeId = event.route.id ?? '';
	// Backend down (UAT-UI-08): keep the session instead of sending the user to sign in as if
	// they had been logged out. The (app) layout answers 503, so the error page (with Retry)
	// renders; an error thrown here would get SvelteKit's bare fallback page instead.
	if (routeId.startsWith('/(app)') && !event.locals.user && !event.locals.unreachable) {
		const next = event.url.pathname + event.url.search;
		redirect(303, `/login?next=${encodeURIComponent(next)}`);
	}

	return resolve(event, {
		transformPageChunk: ({ html }) => html.replace('%theme%', theme)
	});
};

export const handle = sequence(i18n, session);

/**
 * R3-0: the API sees the visitor's address, not this server's, so its per-visitor throttles
 * (login, password reset, invitations, upload links) hold for calls made through the web app.
 * adapter-node takes the address from Caddy's X-Forwarded-For (ADDRESS_HEADER, XFF_DEPTH=1), so a
 * header sent by the browser cannot choose it. Set, never appended: the API trusts one hop.
 */
export const handleFetch: HandleFetch = async ({ event, request, fetch }) => {
	if (!isApiRequest(request.url)) return fetch(request);
	let address = '';
	try {
		address = event.getClientAddress();
	} catch {
		// No address (adapter without one): the API falls back to the connection's own.
	}
	const headers = new Headers(request.headers);
	if (address) headers.set('X-Forwarded-For', address);
	else headers.delete('X-Forwarded-For');
	return fetch(new Request(request, { headers }));
};
