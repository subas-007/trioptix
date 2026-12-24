/** R3-1: the end of a single sign-on: the API's token goes into the session cookie. */
import { redirect, type Cookies } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { isNextSafe } from '#lib/utils/gates.ts';
import { backend, readJson, setTokenCookie } from './backend.ts';

export async function finishSso(
	path: string,
	body: Record<string, string>,
	ctx: { cookies: Cookies; url: URL; fetch: typeof fetch }
): Promise<{ error: string }> {
	let res: Response;
	try {
		res = await backend(null, path, { method: 'POST', json: body }, ctx.fetch);
	} catch {
		return { error: m.server_unreachable() };
	}
	const data = await readJson<{
		token?: string;
		expiry?: string;
		next?: string;
		non_field_errors?: string[];
	}>(res);
	if (res.ok && data?.token) {
		setTokenCookie(ctx.cookies, data.token, data.expiry ?? null, ctx.url.protocol === 'https:');
		// The destination was kept by the API with the state or code, never taken from this URL.
		const next = data.next ?? '/';
		redirect(303, isNextSafe(next) ? next : '/');
	}
	return { error: data?.non_field_errors?.[0] ?? m.sso_failed() };
}
