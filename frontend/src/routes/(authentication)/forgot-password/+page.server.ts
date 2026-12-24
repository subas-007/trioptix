/** R2-2: ask for a reset link. The answer is the same whether or not the address has an account. */
import { fail, redirect } from '@sveltejs/kit';
import { message, superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { backend } from '#lib/server/backend.ts';
import { resetAvailable } from '#lib/server/onboarding.ts';
import { forgotSchema } from './schema.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals, fetch }) => {
	if (locals.user) redirect(303, '/');
	return { form: await superValidate(zod4(forgotSchema)), available: await resetAvailable(fetch) };
};

export const actions: Actions = {
	default: async ({ request, fetch }) => {
		const form = await superValidate(request, zod4(forgotSchema));
		if (!form.valid) return fail(400, { form });
		let res: Response;
		try {
			res = await backend(
				null,
				'/iam/password-reset/',
				{ method: 'POST', json: { email: form.data.email } },
				fetch
			);
		} catch {
			return message(form, { type: 'error', text: m.server_unreachable() }, { status: 502 });
		}
		if (res.status === 429) {
			return message(form, { type: 'error', text: m.forgot_too_many() }, { status: 429 });
		}
		if (!res.ok) return message(form, { type: 'error', text: m.server_unreachable() }, { status: 502 });
		return message(form, { type: 'success', text: m.forgot_sent() });
	}
};
