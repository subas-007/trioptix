/** R3-1: two-factor sign-in is required and this account has none: set up an app first. */
import { fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { backend, readJson, setTokenCookie } from '#lib/server/backend.ts';
import { clearChallenge, readChallenge } from '#lib/server/twoFactor.ts';
import type { Actions, PageServerLoad } from './$types';

interface Authenticator {
	secret: string;
	otpauth_uri: string;
	qr_svg: string;
}

export const load: PageServerLoad = async ({ cookies, locals, fetch }) => {
	// Right after the code is confirmed the person is signed in and the codes must still show:
	// no redirect here (the page offers Continue).
	if (locals.user) return { app: null, next: '/', signedIn: true };
	const challenge = readChallenge(cookies, 'enroll');
	// No redirect: right after the code is confirmed the challenge is gone and the codes show.
	if (!challenge) return { app: null, next: '/', signedIn: false };
	const res = await backend(
		null,
		'/iam/login/enroll/',
		{ method: 'POST', json: { challenge: challenge.challenge } },
		fetch
	).catch(() => null);
	const app = res?.ok ? await readJson<Authenticator>(res) : null;
	if (!app) {
		clearChallenge(cookies);
		return { app: null, next: '/', signedIn: false };
	}
	return {
		app: {
			secret: app.secret,
			qr: `data:image/svg+xml;base64,${Buffer.from(app.qr_svg).toString('base64')}`
		},
		next: challenge.next,
		signedIn: false
	};
};

export const actions: Actions = {
	default: async ({ request, cookies, url, fetch }) => {
		const challenge = readChallenge(cookies, 'enroll');
		if (!challenge) return fail(400, { error: m.tf_expired(), expired: true });
		const code = String((await request.formData()).get('code') ?? '').trim();
		if (!code) return fail(400, { error: m.tf_code_required() });
		let res: Response;
		try {
			res = await backend(
				null,
				'/iam/login/enroll/confirm/',
				{ method: 'POST', json: { challenge: challenge.challenge, code } },
				fetch
			);
		} catch {
			return fail(502, { error: m.server_unreachable() });
		}
		const body = await readJson<{
			token?: string;
			expiry?: string;
			recovery_codes?: string[];
			challenge?: string[];
		}>(res);
		if (res.ok && body?.token) {
			clearChallenge(cookies);
			setTokenCookie(cookies, body.token, body.expiry ?? null, url.protocol === 'https:');
			// Signed in now; the codes are shown once before going on.
			return { codes: body.recovery_codes ?? [], next: challenge.next };
		}
		if (body?.challenge) {
			clearChallenge(cookies);
			return fail(400, { error: m.tf_expired(), expired: true });
		}
		return fail(400, { error: m.tf_code_invalid() });
	}
};
