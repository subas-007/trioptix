/** R2-2: set a new password from an emailed link (single-use, one hour). */
import { fail, redirect } from '@sveltejs/kit';
import { message, setError, superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { backend, readJson, splitErrors } from '#lib/server/backend.ts';
import type { ApiErrors } from '#lib/types.ts';
import { resetSchema } from './schema.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals }) => {
	if (locals.user) redirect(303, '/');
	return { form: await superValidate(zod4(resetSchema)) };
};

export const actions: Actions = {
	default: async ({ request, params, fetch }) => {
		const form = await superValidate(request, zod4(resetSchema));
		const password = form.data.new_password;
		form.data.new_password = '';
		if (!form.valid) return fail(400, { form });
		let res: Response;
		try {
			res = await backend(
				null,
				'/iam/password-reset/confirm/',
				{ method: 'POST', json: { uid: params.uid, token: params.token, new_password: password } },
				fetch
			);
		} catch {
			return message(form, { type: 'error', text: m.server_unreachable() }, { status: 502 });
		}
		if (res.ok) return message(form, { type: 'success', text: m.reset_done() });
		const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
		if (fieldErrors.token) return message(form, { type: 'invalid', text: m.link_invalid() }, { status: 400 });
		if (fieldErrors.new_password) setError(form, 'new_password', fieldErrors.new_password);
		return message(
			form,
			{ type: 'error', text: formErrors.join(' ') || m.non_field_error() },
			{ status: 400 }
		);
	}
};
