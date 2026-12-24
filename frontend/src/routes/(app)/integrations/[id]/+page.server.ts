import { error, fail, redirect } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { getJson } from '#lib/server/crud.ts';
import type { ApiErrors } from '#lib/types.ts';
import { getModel, holdsAnywhere } from '#lib/utils/crud.ts';
import type { Connection, Targets } from '#lib/utils/integrations.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** One connection: its settings, field mapping and troubleshooter (release 2, request 4). */
export const load: PageServerLoad = async (event) => {
	if (!holdsAnywhere(event.locals.user!.permissions, 'view_connection')) error(403, m.error_403_title());
	if (!UUID.test(event.params.id)) error(404, m.error_404_title());
	const [connection, targets] = await Promise.all([
		getJson<Connection & { permissions?: { change: boolean; delete: boolean } }>(
			event,
			`/integrations/connections/${event.params.id}/`
		),
		getJson<Targets>(event, '/integrations/targets/')
	]);
	const fields = targets.modules.find((t) => t.module === connection.module)?.fields ?? [];
	return {
		connection,
		fields,
		transforms: targets.transforms,
		maxRecords: targets.max_records,
		moduleLabel: getModel(connection.module)?.plural() ?? connection.module,
		canChange: connection.permissions?.change ?? false,
		canDelete: connection.permissions?.delete ?? false,
		title: connection.name,
		crumbs: [{ label: m.ih_title(), href: '/integrations' }, { label: connection.name }]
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
		const res = await api(event, `/integrations/connections/${event.params.id}/`, {
			method: 'PATCH',
			json: payload
		});
		if (res.ok) return { saved: true };
		const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
		if (res.status === 403) formErrors.push(m.error_403_body());
		return fail(res.status >= 500 ? 502 : res.status, {
			errors: formErrors.length || Object.keys(fieldErrors).length ? formErrors : [m.non_field_error()],
			fieldErrors
		});
	},
	delete: async (event) => {
		const res = await api(event, `/integrations/connections/${event.params.id}/`, { method: 'DELETE' });
		if (res.ok) redirect(303, '/integrations');
		return fail(res.status >= 500 ? 502 : res.status, { errors: [m.error_403_body()], fieldErrors: {} });
	}
};
