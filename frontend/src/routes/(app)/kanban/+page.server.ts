/** R2-6: applied controls by status. Moving a card is the same PATCH, and the same rights, as the form. */
import { fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { ApiErrors, ApiObject, Choice, Page } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const LIMIT = 500;

export const load: PageServerLoad = async (event) => {
	const { folder } = await event.parent();
	const query = new URLSearchParams({ limit: String(LIMIT), ordering: 'eta' });
	if (folder) query.set('folder', folder);
	const category = event.url.searchParams.get('category');
	if (category) query.set('category', category);
	const [rows, statuses, categories] = await Promise.all([
		api(event, `/applied-controls/?${query}`),
		api(event, '/applied-controls/status/'),
		api(event, '/applied-controls/category/')
	]);
	const page = rows.ok ? await readJson<Page<ApiObject>>(rows) : null;
	return {
		title: m.nav_kanban(),
		crumbs: [
			{ label: m.model_appliedcontrol_plural(), href: '/applied-controls' },
			{ label: m.nav_kanban() }
		],
		cards: page?.results ?? [],
		total: page?.count ?? 0,
		limit: LIMIT,
		loadError: rows.ok ? null : m.load_failed(),
		statuses: statuses.ok ? ((await readJson<Choice[]>(statuses)) ?? []) : [],
		categories: categories.ok ? ((await readJson<Choice[]>(categories)) ?? []) : [],
		category: category ?? '',
		canChange: holdsAnywhere(event.locals.user?.permissions, 'change_appliedcontrol')
	};
};

export const actions: Actions = {
	move: async (event) => {
		const data = await event.request.formData();
		const id = String(data.get('id') ?? '');
		const status = String(data.get('status') ?? '');
		if (!UUID.test(id) || !status) return fail(400, { moveError: m.non_field_error() });
		const res = await api(event, `/applied-controls/${id}/`, { method: 'PATCH', json: { status } });
		if (res.ok) return { moved: id };
		const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
		const text = [...formErrors, ...Object.values(fieldErrors).flat()].join(' ');
		return fail(res.status >= 500 ? 502 : res.status, {
			moveError: text || (res.status === 403 ? m.error_403_body() : m.non_field_error())
		});
	}
};
