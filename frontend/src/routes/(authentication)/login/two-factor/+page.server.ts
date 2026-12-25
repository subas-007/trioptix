/** R3-1: the second sign-in step: a code from the app, a recovery code, or a security key. */
import { fail, redirect } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { backend, readJson, setTokenCookie } from '#lib/server/backend.ts';
import { clearChallenge, readChallenge } from '#lib/server/twoFactor.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = ({ cookies, locals }) => {
	if (locals.user) redirect(303, '/');
	const challenge = readChallenge(cookies, 'verify');
	if (!challenge) redirect(303, '/login');
	return { methods: challenge.methods };
};

type Answer = { code?: string; recovery_code?: string; credential?: unknown };

async function answer(event: Parameters<Actions[string]>[0], body: Answer) {
	const { cookies, url, fetch } = event;
	const challenge = readChallenge(cookies, 'verify');
	if (!challenge) return fail(400, { error: m.tf_expired(), expired: true });
	let res: Response;
	try {
		res = await backend(
			null,
			'/iam/login/verify/',
			{ method: 'POST', json: { challenge: challenge.challenge, ...body } },
			fetch
		);
	} catch {
		return fail(502, { error: m.server_unreachable() });
	}
	const data = await readJson<{ token?: string; expiry?: string; challenge?: string[]; code?: string[] }>(
		res
	);
	if (res.ok && data?.token) {
		clearChallenge(cookies);
		setTokenCookie(cookies, data.token, data.expiry ?? null, url.protocol === 'https:');
		redirect(303, challenge.next);
	}
	if (data?.challenge) {
		clearChallenge(cookies);
		return fail(400, { error: m.tf_expired(), expired: true });
	}
	return fail(400, { error: body.credential ? m.tf_key_failed() : m.tf_code_invalid() });
}

export const actions: Actions = {
	code: async (event) => {
		const form = await event.request.formData();
		const code = String(form.get('code') ?? '').trim();
		const recovery = String(form.get('recovery_code') ?? '').trim();
		if (!code && !recovery) return fail(400, { error: m.tf_code_required() });
		return answer(event, recovery ? { recovery_code: recovery } : { code });
	},
	key: async (event) => {
		const raw = String((await event.request.formData()).get('credential') ?? '');
		let credential: unknown;
		try {
			credential = JSON.parse(raw);
		} catch {
			return fail(400, { error: m.tf_key_failed() });
		}
		return answer(event, { credential });
	}
};
