import { error, fail, redirect } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { getJson } from '#lib/server/crud.ts';
import type { ApiErrors } from '#lib/types.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { LibraryDraft } from '#lib/utils/libraryDraft.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** The library API answers `{errors: [...]}`; anything else falls back to DRF's shapes. */
async function reasons(res: Response): Promise<string[]> {
	const body = await readJson<ApiErrors & { errors?: string[] }>(res);
	if (Array.isArray(body?.errors) && body.errors.length) return body.errors.map(String);
	const { formErrors, fieldErrors } = splitErrors(body);
	const all = [...formErrors, ...Object.values(fieldErrors).flat()];
	return all.length ? all : [res.status === 403 ? m.error_403_body() : m.non_field_error()];
}

/** R3-6: one library draft in the builder. */
export const load: PageServerLoad = async (event) => {
	if (!UUID.test(event.params.id)) error(404, m.error_404_title());
	const draft = await getJson<LibraryDraft>(event, `/library-drafts/${event.params.id}/`);
	return {
		draft,
		canPublish: holdsAnywhere(event.locals.user!.permissions, 'add_storedlibrary'),
		title: draft.name,
		crumbs: [{ label: m.nav_libraries(), href: '/libraries' }, { label: draft.name }]
	};
};

export const actions: Actions = {
	save: async (event) => {
		const data = await event.request.formData();
		let content: unknown;
		try {
			content = JSON.parse(String(data.get('content') ?? ''));
		} catch {
			return fail(400, { errors: [m.non_field_error()] });
		}
		const res = await api(event, `/library-drafts/${event.params.id}/`, {
			method: 'PATCH',
			json: { name: String(data.get('name') ?? '').trim(), content }
		});
		if (res.ok) return { saved: true };
		return fail(res.status >= 500 ? 502 : 400, { errors: await reasons(res) });
	},
	publish: async (event) => {
		const res = await api(event, `/library-drafts/${event.params.id}/publish/`, { method: 'POST' });
		if (res.ok) {
			const out = await readJson<{ version: number; loaded: boolean }>(res);
			return { published: out?.version ?? 0, loaded: Boolean(out?.loaded) };
		}
		return fail(res.status >= 500 ? 502 : 400, { errors: await reasons(res) });
	},
	delete: async (event) => {
		const res = await api(event, `/library-drafts/${event.params.id}/`, { method: 'DELETE' });
		if (res.ok) redirect(303, '/libraries');
		return fail(res.status >= 500 ? 502 : 400, { errors: await reasons(res) });
	}
};
