/** R2-2: accept an invitation: choose a password, join the group, and sign in. */
import { error, fail, redirect } from '@sveltejs/kit';
import { message, setError, superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { backend, readJson, setTokenCookie, splitErrors } from '#lib/server/backend.ts';
import { previewInvitation } from '#lib/server/onboarding.ts';
import type { ApiErrors } from '#lib/types.ts';
import { inviteSchema } from './schema.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals, params, fetch }) => {
	if (locals.user) redirect(303, '/');
	const invitation = await previewInvitation(params.token, fetch);
	if (invitation === 'unreachable') error(503, m.server_unreachable());
	return { invitation, form: await superValidate(zod4(inviteSchema)) };
};

export const actions: Actions = {
	default: async ({ request, params, cookies, url, fetch }) => {
		const form = await superValidate(request, zod4(inviteSchema));
		const password = form.data.password;
		form.data.password = '';
		if (!form.valid) return fail(400, { form });
		let res: Response;
		try {
			res = await backend(
				null,
				'/iam/invitation/accept/',
				{ method: 'POST', json: { ...form.data, password, token: params.token } },
				fetch
			);
		} catch {
			return message(form, { type: 'error', text: m.server_unreachable() }, { status: 502 });
		}
		if (res.ok) {
			const body = await readJson<{ token?: string; expiry?: string | null; sign_in?: boolean }>(res);
			// R3-1: with two-factor sign-in required, the account is made and the person signs in next.
			if (body?.sign_in) redirect(303, '/login?joined=1');
			if (!body?.token)
				return message(form, { type: 'error', text: m.server_unreachable() }, { status: 502 });
			setTokenCookie(cookies, body.token, body.expiry ?? null, url.protocol === 'https:');
			redirect(303, '/');
		}
		const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
		if (fieldErrors.password) setError(form, 'password', fieldErrors.password);
		const text = [...(fieldErrors.token ?? []), ...formErrors].join(' ');
		if (text || !fieldErrors.password) {
			return message(form, { type: 'error', text: text || m.non_field_error() }, { status: 400 });
		}
		return fail(400, { form });
	}
};
