import { error, fail, redirect } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { getJson } from '#lib/server/crud.ts';
import type { ApiErrors, Page } from '#lib/types.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { Connection, Targets } from '#lib/utils/integrations.ts';
import type { Actions, PageServerLoad } from './$types';

/** API integration hub (release 2, request 4): every connection, by the module it feeds. Admins only. */
export const load: PageServerLoad = async (event) => {
	if (!holdsAnywhere(event.locals.user!.permissions, 'view_connection')) error(403, m.error_403_title());
	const [page, targets] = await Promise.all([
		getJson<Page<Connection>>(event, '/integrations/connections/?limit=500'),
		getJson<Targets>(event, '/integrations/targets/')
	]);
	return {
		connections: page.results,
		targets,
		canAdd: holdsAnywhere(event.locals.user!.permissions, 'add_connection'),
		title: m.ih_title(),
		crumbs: [{ label: m.ih_title() }]
	};
};

export const actions: Actions = {
	create: async (event) => {
		const data = await event.request.formData();
		const kind = String(data.get('kind') ?? 'import');
		const values = {
			name: String(data.get('name') ?? '').trim(),
			kind,
			module: String(data.get('module') ?? ''),
			target_folder: String(data.get('target_folder') ?? ''),
			base_url: String(data.get('base_url') ?? '').trim(),
			project_key: String(data.get('project_key') ?? '').trim(),
			table: String(data.get('table') ?? '').trim()
		};
		// R3-4: a ticket connection has no module or target domain; it has a project or a table.
		const json =
			kind === 'import'
				? {
						name: values.name,
						module: values.module,
						target_folder: values.target_folder,
						base_url: values.base_url
					}
				: {
						name: values.name,
						kind,
						base_url: values.base_url,
						ticket_config: kind === 'jira' ? { project_key: values.project_key } : { table: values.table }
					};
		const res = await api(event, '/integrations/connections/', { method: 'POST', json });
		if (res.ok) {
			const made = await readJson<{ id: string }>(res);
			redirect(303, `/integrations/${made!.id}?created=1`);
		}
		const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
		if (res.status === 403) formErrors.push(m.error_403_body());
		return fail(res.status >= 500 ? 502 : res.status, {
			values,
			fieldErrors,
			formErrors: formErrors.length || Object.keys(fieldErrors).length ? formErrors : [m.non_field_error()]
		});
	}
};
