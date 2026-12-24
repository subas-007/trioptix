/** Sign-in (FR-AUTH-01/04, SEQ-01): the token goes into an httpOnly cookie, never to the browser. */
import { fail, redirect } from '@sveltejs/kit';
import { message, superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { backend, readJson, setTokenCookie } from '#lib/server/backend.ts';
import { resetAvailable } from '#lib/server/onboarding.ts';
import { setChallenge, type Step } from '#lib/server/twoFactor.ts';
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

interface Provider {
	kind: 'oidc' | 'saml';
	label: string;
}

async function providers(fetchFn: typeof fetch): Promise<Provider[]> {
	try {
		const res = await backend(null, '/iam/sso/providers/', {}, fetchFn);
		if (!res.ok) return [];
		return (await readJson<{ providers: Provider[] }>(res))?.providers ?? [];
	} catch {
		return [];
	}
}

export const load: PageServerLoad = async ({ locals, url, fetch }) => {
	if (locals.user) redirect(303, landing(url.searchParams.get('next')));
	return {
		form: await superValidate(zod4(loginSchema)),
		firstRun: await firstRunAvailable(fetch),
		// R3-1: single sign-on buttons, and a refusal sent back by the SAML step.
		providers: await providers(fetch),
		ssoError: url.searchParams.get('sso_error'),
		// R3-1: an invitation accepted where two-factor sign-in is required: sign in next.
		joined: url.searchParams.get('joined') === '1',
		// R2-2: shown only where the instance sends email.
		resetAvailable: await resetAvailable(fetch)
	};
};

export const actions: Actions = {
	login: async ({ request, cookies, url, fetch }) => {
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
		if (res.status === 403) {
			// R3-1: the password was right, but this account signs in through single sign-on.
			const body = await readJson<{ detail?: string }>(res);
			return message(form, body?.detail ?? m.invalid_credentials(), { status: 403 });
		}
		if (!res.ok) {
			// LG-01: one message for every failure, whatever the cause.
			return message(form, m.invalid_credentials(), { status: 400 });
		}
		const body = await readJson<{
			token?: string;
			expiry?: string | null;
			two_factor?: Step;
			challenge?: string;
			methods?: string[];
		}>(res);
		const next = landing(url.searchParams.get('next'));
		if (body?.two_factor && body.challenge) {
			// R3-1: no token yet. The second step (or required enrolment) comes first.
			setChallenge(
				cookies,
				{ step: body.two_factor, challenge: body.challenge, methods: body.methods ?? [], next },
				url.protocol === 'https:'
			);
			redirect(303, body.two_factor === 'enroll' ? '/login/enroll' : '/login/two-factor');
		}
		if (!body?.token) return message(form, m.server_unreachable(), { status: 502 });
		setTokenCookie(cookies, body.token, body.expiry ?? null, url.protocol === 'https:');
		redirect(303, next);
	},

	/** R3-1: single sign-on. The API gives the identity provider's address; the browser goes there. */
	sso: async ({ request, url, fetch }) => {
		const kind = String((await request.formData()).get('kind') ?? '');
		if (kind !== 'oidc' && kind !== 'saml') return fail(400, { ssoError: m.sso_failed() });
		let res: Response;
		try {
			res = await backend(
				null,
				`/iam/sso/${kind}/start/`,
				{ method: 'POST', json: { next: landing(url.searchParams.get('next')) } },
				fetch
			);
		} catch {
			return fail(502, { ssoError: m.server_unreachable() });
		}
		const body = await readJson<{ url?: string; non_field_errors?: string[] }>(res);
		if (!res.ok || !body?.url) return fail(400, { ssoError: body?.non_field_errors?.[0] ?? m.sso_failed() });
		redirect(303, body.url);
	}
};
