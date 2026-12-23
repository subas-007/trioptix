/** First run (Spec §8.2, §11.3.1, FR-AUTH-12): admin → first domain + perimeter → demo data (FR-PLT-10). */
import { fail, redirect, type RequestEvent } from '@sveltejs/kit';
import { message, setError, superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { api, backend, readJson, setTokenCookie, splitErrors } from '#lib/server/backend.ts';
import type { ApiErrors, ApiObject } from '#lib/types.ts';
import { adminSchema, domainSchema } from './schema.ts';
import type { Actions, PageServerLoad } from './$types';

function stepOf(url: URL): 1 | 2 | 3 {
	const step = Number(url.searchParams.get('step'));
	return step === 2 || step === 3 ? step : 1;
}

export const load: PageServerLoad = async (event) => {
	const { url, locals, fetch } = event;
	const step = stepOf(url);
	if (step > 1) {
		// Steps 2–3 run as the administrator just created.
		if (!locals.user?.is_admin) redirect(303, '/login');
		let demo: { enabled: boolean; loaded: boolean } | null = null;
		if (step === 3) {
			const res = await api(event, '/settings/demo-data/');
			demo = res.ok ? await readJson<{ enabled: boolean; loaded: boolean }>(res) : null;
		}
		return { step, available: true, admin: null, domain: await superValidate(zod4(domainSchema)), demo };
	}
	const res = await backend(null, '/iam/first-run/', {}, fetch).catch(() => null);
	const available = Boolean(res?.ok && (await readJson<{ available: boolean }>(res))?.available);
	return { step, available, admin: await superValidate(zod4(adminSchema)), domain: null };
};

function applyErrors(
	form: Parameters<typeof setError>[0],
	body: ApiErrors | null,
	map: Record<string, string> = {}
) {
	const { fieldErrors, formErrors } = splitErrors(body);
	for (const [field, messages] of Object.entries(fieldErrors)) {
		const target = map[field] ?? field;
		if (target in form.data) setError(form, target as never, messages);
		else formErrors.push(...messages);
	}
	return formErrors;
}

export const actions: Actions = {
	admin: async ({ request, cookies, url, fetch }) => {
		const form = await superValidate(request, zod4(adminSchema));
		const payload = { ...form.data };
		form.data.password = '';
		if (!form.valid) return fail(400, { admin: form });

		const res = await backend(null, '/iam/first-run/', { method: 'POST', json: payload }, fetch);
		if (res.status === 403) return message(form, m.first_run_unavailable(), { status: 403 });
		if (!res.ok) {
			const formErrors = applyErrors(form, await readJson<ApiErrors>(res));
			return message(form, formErrors.join(' ') || m.non_field_error(), { status: 400 });
		}
		const body = await readJson<{ token: string; expiry: string | null }>(res);
		if (!body?.token) return message(form, m.server_unreachable(), { status: 502 });
		setTokenCookie(cookies, body.token, body.expiry, url.protocol === 'https:');
		redirect(303, '/first-run?step=2');
	},

	domain: async (event: RequestEvent) => {
		const form = await superValidate(event.request, zod4(domainSchema));
		if (!form.valid) return fail(400, { domain: form });

		const folderRes = await api(event, '/folders/', { method: 'POST', json: { name: form.data.domain } });
		if (!folderRes.ok) {
			const formErrors = applyErrors(form, await readJson<ApiErrors>(folderRes), { name: 'domain' });
			return message(form, formErrors.join(' ') || m.non_field_error(), { status: 400 });
		}
		const folder = await readJson<ApiObject>(folderRes);
		const perimRes = await api(event, '/perimeters/', {
			method: 'POST',
			json: { name: form.data.perimeter, folder: folder?.id }
		});
		if (!perimRes.ok) {
			const formErrors = applyErrors(form, await readJson<ApiErrors>(perimRes), { name: 'perimeter' });
			return message(form, formErrors.join(' ') || m.non_field_error(), { status: 400 });
		}
		redirect(303, '/first-run?step=3');
	},

	demo: async (event: RequestEvent) => {
		const res = await api(event, '/settings/demo-data/', { method: 'POST' });
		if (!res.ok) {
			const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
			const text = [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.non_field_error();
			return fail(res.status >= 500 ? 502 : res.status, { demoError: text });
		}
		redirect(303, '/analytics?welcome=1');
	}
};
