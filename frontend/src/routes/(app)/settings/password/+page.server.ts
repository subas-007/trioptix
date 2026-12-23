import { fail } from '@sveltejs/kit';
import { message, setError, superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import type { ApiErrors } from '#lib/types.ts';
import { passwordSchema } from './schema.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async () => ({
	title: m.change_password(),
	crumbs: [{ label: m.settings_title(), href: '/settings' }, { label: m.change_password() }],
	form: await superValidate(zod4(passwordSchema))
});

export const actions: Actions = {
	default: async (event) => {
		const form = await superValidate(event.request, zod4(passwordSchema));
		const payload = { old_password: form.data.old_password, new_password: form.data.new_password };
		form.data.old_password = '';
		form.data.new_password = '';
		if (!form.valid) return fail(400, { form });
		const res = await api(event, '/iam/change-password/', { method: 'POST', json: payload });
		if (res.ok) return message(form, { type: 'success', text: m.password_changed() });
		const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
		for (const [field, messages] of Object.entries(fieldErrors)) {
			if (field === 'old_password' || field === 'new_password') setError(form, field, messages);
			else formErrors.push(...messages);
		}
		return message(
			form,
			{ type: 'error', text: formErrors.join(' ') || m.non_field_error() },
			{ status: 400 }
		);
	}
};
