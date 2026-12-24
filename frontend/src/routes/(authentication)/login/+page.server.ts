/** Sign-in (FR-AUTH-01/04, SEQ-01): the token goes into an httpOnly cookie, never to the browser. */
import { fail, redirect } from '@sveltejs/kit';
import { message, superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { backend, readJson, setTokenCookie } from '#lib/server/backend.ts';
import { resetAvailable } from '#lib/server/onboarding.ts';
import { isNextSafe } from '#lib/utils/gates.ts';
import { loginSchema } from './schema.ts';
import type { Actions, PageServerLoad } from './$types';

/** LG-22: a safe `next`, else "/", which sends each user to its home (auditees: My assignments). */
function landing(next: string | null): string {
	return isNextSafe(next) ? next : '/';
}

async function firstRunAvailable(fetchFn: typeof fetch): Promise<boolean> {
	try {
		const res = await backend(null, '/iam/first-run/', {}, fetchFn);
		return res.ok && Boolean((await readJson<{ available: boolean }>(res))?.available);
	} catch {
		return false;
	}
}

export const load: PageServerLoad = async ({ locals, url, fetch }) => {
	if (locals.user) redirect(303, landing(url.searchParams.get('next')));
	return {
		form: await superValidate(zod4(loginSchema)),
		firstRun: await firstRunAvailable(fetch),
		// R2-2: shown only where the instance sends email.
		resetAvailable: await resetAvailable(fetch)
	};
};

export const actions: Actions = {
	default: async ({ request, cookies, url, fetch }) => {
		const form = await superValidate(request, zod4(loginSchema));
		const { email, password } = form.data;
		// The password is never sent back to the page; the email is kept (§11.4).
		form.data.password = '';
		if (!form.valid) return fail(400, { form });

		let res: Response;
		try {
			res = await backend(null, '/iam/login/', { method: 'POST', json: { email, password } }, fetch);
		} catch {
			return message(form, m.server_unreachable(), { status: 502 });
		}
		if (res.status === 429) return message(form, m.too_many_attempts(), { status: 429 });
		if (!res.ok) {
			// LG-01: one message for every failure, whatever the cause.
			return message(form, m.invalid_credentials(), { status: 400 });
		}
		const body = await readJson<{ token: string; expiry: string | null }>(res);
		if (!body?.token) return message(form, m.server_unreachable(), { status: 502 });
		setTokenCookie(cookies, body.token, body.expiry, url.protocol === 'https:');
		redirect(303, landing(url.searchParams.get('next')));
	}
};
