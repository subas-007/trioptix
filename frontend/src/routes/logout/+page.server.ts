import { redirect } from '@sveltejs/kit';
import { backend, TOKEN_COOKIE } from '#lib/server/backend.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = () => redirect(303, '/');

export const actions: Actions = {
	default: async ({ cookies, locals, fetch }) => {
		if (locals.token) {
			await backend(locals.token, '/iam/logout/', { method: 'POST' }, fetch).catch(() => undefined);
		}
		cookies.delete(TOKEN_COOKIE, { path: '/' });
		redirect(303, '/login');
	}
};
