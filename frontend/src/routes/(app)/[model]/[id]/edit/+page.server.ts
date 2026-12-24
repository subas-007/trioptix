import { error, redirect } from '@sveltejs/kit';
import { superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { effectiveModel, getJson, loadChoices, loadPermissionOptions, saveAction } from '#lib/server/crud.ts';
import { labelOf } from '#lib/utils/crud.ts';
import { schemaFor, toFormValues } from '#lib/utils/schema.ts';
import type { ApiObject } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const load: PageServerLoad = async (event) => {
	const { def, schema } = await effectiveModel(event, event.params.model);
	if (!UUID.test(event.params.id)) error(404, m.error_404_title());
	const obj = await getJson<ApiObject>(event, `/${def.endpoint}/${event.params.id}/`);
	if (def.openAt) redirect(303, def.openAt(obj));
	// LG-23: no edit form without the right; the API would refuse the save anyway.
	if (
		!obj.permissions?.change ||
		(def.builtinReadOnly && obj.builtin) ||
		(def.libraryReadOnly && obj.library)
	) {
		error(403, m.error_403_title());
	}
	const { values, refs } = toFormValues(def, obj);
	const name = labelOf(def, obj);
	return {
		urlModel: def.urlModel,
		form: await superValidate(values, zod4(schemaFor(def, 'edit')), { errors: false }),
		refs,
		schema,
		choices: await loadChoices(event, def),
		permissionOptions: def.fields.some((f) => f.kind === 'codenames')
			? await loadPermissionOptions(event)
			: [],
		title: `${m.edit()} — ${name}`,
		crumbs: [
			{ label: def.plural(), href: `/${def.urlModel}` },
			{ label: name, href: `/${def.urlModel}/${obj.id}` },
			{ label: m.edit() }
		]
	};
};

export const actions: Actions = {
	default: async (event) => {
		const { def } = await effectiveModel(event, event.params.model);
		const result = await saveAction(event, def, 'edit', event.params.id);
		if ('form' in result && result.form.valid && result.form.message?.type === 'success') {
			redirect(303, `/${def.urlModel}/${event.params.id}`);
		}
		return result;
	}
};
