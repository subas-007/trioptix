import { superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson } from '#lib/server/backend.ts';
import {
	deleteAction,
	effectiveModel,
	loadChoices,
	loadFilterOptions,
	loadPermissionOptions,
	modelOr404,
	saveAction
} from '#lib/server/crud.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import { schemaFor } from '#lib/utils/schema.ts';
import type { ApiObject, Page } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

const PASSTHROUGH = ['search', 'ordering', 'limit', 'offset'];

export const load: PageServerLoad = async (event) => {
	const { def, schema } = await effectiveModel(event, event.params.model);
	const user = event.locals.user!;
	const query = new URLSearchParams();
	for (const key of PASSTHROUGH) {
		const value = event.url.searchParams.get(key);
		if (value) query.set(key, value);
	}
	if (!query.has('limit')) query.set('limit', '50');
	if (!query.has('ordering') && def.defaultOrdering) query.set('ordering', def.defaultOrdering);
	for (const filter of def.filters) {
		if (filter.field === 'folder') continue; // set below, once validated
		const value = event.url.searchParams.get(filter.field);
		if (value) query.set(filter.field, value);
	}
	for (const [key, value] of Object.entries(def.fixed ?? {})) query.set(key, value);
	// The domain switcher narrows every list that has a domain (§11.1): ?folder= first, then the
	// remembered one, and only a domain the user can still see (the layout already checked the cookie).
	const { domains, folder: saved } = await event.parent();
	const asked = event.url.searchParams.get('folder');
	const folder = asked && domains.some((d) => d.id === asked) ? asked : saved;
	if (folder && def.filters.some((f) => f.field === 'folder')) query.set('folder', folder);
	// FR-RPT-03: the export is the same query without paging, through the same-origin proxy.
	const exportQuery = new URLSearchParams(query);
	exportQuery.delete('limit');
	exportQuery.delete('offset');

	const [res, choices, filterOptions] = await Promise.all([
		api(event, `/${def.endpoint}/?${query}`),
		loadChoices(event, def),
		loadFilterOptions(event, def)
	]);
	let rows: Page<ApiObject> | null = null;
	let loadError: string | null = null;
	if (res.ok) rows = await readJson<Page<ApiObject>>(res);
	else loadError = res.status === 403 ? m.error_403_body() : m.load_failed();

	const canAdd = !def.noCreate && holdsAnywhere(user.permissions, `add_${def.model}`);
	return {
		urlModel: def.urlModel,
		title: def.plural(),
		crumbs: [{ label: def.plural() }],
		rows,
		loadError,
		choices,
		filterOptions,
		canAdd,
		schema,
		// A ?folder= the user can't see was not applied, so no chip shows it as a filter.
		ignoredFilters: asked && asked !== folder ? ['folder'] : [],
		exportHref: `/fe-api/${def.endpoint}/export/csv/?${exportQuery}`,
		zipHref: def.revisions ? `/fe-api/${def.endpoint}/export/zip/?${exportQuery}` : null,
		permissionOptions:
			def.fields.some((f) => f.kind === 'codenames') && canAdd ? await loadPermissionOptions(event) : [],
		form: canAdd ? await superValidate(zod4(schemaFor(def, 'create'))) : null
	};
};

export const actions: Actions = {
	create: async (event) => saveAction(event, (await effectiveModel(event, event.params.model)).def, 'create'),
	delete: (event) => deleteAction(event, modelOr404(event.params.model))
};
