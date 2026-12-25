import { error, fail, redirect } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { getJson } from '#lib/server/crud.ts';
import type { ApiErrors } from '#lib/types.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { Metric, Source } from '#lib/utils/metrics.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** R3-5: one metric, or a new one: its definition, its value now and its history. */
export const load: PageServerLoad = async (event) => {
	const isNew = event.params.id === 'new';
	if (!isNew && !UUID.test(event.params.id)) error(404, m.error_404_title());
	const perms = event.locals.user!.permissions;
	if (isNew && !holdsAnywhere(perms, 'add_metric')) error(403, m.error_403_title());
	const [metric, sources] = await Promise.all([
		isNew ? Promise.resolve(null) : getJson<Metric>(event, `/metrics/${event.params.id}/`),
		getJson<Source[]>(event, '/metrics/sources/')
	]);
	const { folder } = await event.parent();
	const name = metric?.name ?? m.mt_new();
	return {
		metric,
		sources,
		defaultFolder: folder,
		canChange: isNew || Boolean(metric?.permissions?.change),
		canDelete: Boolean(metric?.permissions?.delete),
		title: name,
		crumbs: [{ label: m.nav_metrics(), href: '/metrics' }, { label: name }]
	};
};

export const actions: Actions = {
	save: async (event) => {
		const data = await event.request.formData();
		let payload: unknown;
		try {
			payload = JSON.parse(String(data.get('payload') ?? ''));
		} catch {
			return fail(400, { errors: [m.non_field_error()], fieldErrors: {} });
		}
		const isNew = event.params.id === 'new';
		const res = await api(event, isNew ? '/metrics/' : `/metrics/${event.params.id}/`, {
			method: isNew ? 'POST' : 'PATCH',
			json: payload
		});
		if (res.ok) {
			if (!isNew) return { saved: true };
			const made = await readJson<{ id: string }>(res);
			redirect(303, `/metrics/${made!.id}?created=1`);
		}
		const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
		if (res.status === 403) formErrors.push(m.error_403_body());
		return fail(res.status >= 500 ? 502 : res.status, {
			errors: formErrors.length || Object.keys(fieldErrors).length ? formErrors : [m.non_field_error()],
			fieldErrors
		});
	},
	delete: async (event) => {
		const res = await api(event, `/metrics/${event.params.id}/`, { method: 'DELETE' });
		if (res.ok) redirect(303, '/metrics');
		return fail(res.status >= 500 ? 502 : res.status, { errors: [m.error_403_body()], fieldErrors: {} });
	}
};
