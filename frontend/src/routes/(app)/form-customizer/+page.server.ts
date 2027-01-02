import { error, fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { loadFormSchema } from '#lib/server/crud.ts';
import { getModel, holdsAnywhere } from '#lib/utils/crud.ts';
import { CUSTOMIZABLE, isCustomizable, schemaIdOf, typeOfKind } from '#lib/utils/formSchema.ts';
import type { ApiErrors } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

/** Admin → Form customizer (release 2, request 2). Administrators only, as the API. */
export const load: PageServerLoad = async (event) => {
	if (!holdsAnywhere(event.locals.user!.permissions, 'change_formschema')) error(403, m.error_403_title());
	const asked = event.url.searchParams.get('module') ?? 'assets';
	const module = isCustomizable(asked) ? asked : 'assets';
	const def = getModel(module)!;
	const schema = await loadFormSchema(event, module);
	return {
		module,
		modules: CUSTOMIZABLE.map((key) => ({ value: key, label: getModel(key)!.plural() })),
		builtins: def.fields.map((f) => ({
			name: schemaIdOf(f),
			label: f.label(),
			type: typeOfKind(f),
			platformRequired: Boolean(f.required),
			hint: f.hint?.() ?? ''
		})),
		schema,
		title: m.fc_title(),
		crumbs: [{ label: m.fc_title() }]
	};
};

export const actions: Actions = {
	save: async (event) => {
		const data = await event.request.formData();
		const module = String(data.get('module') ?? '');
		if (!isCustomizable(module)) return fail(400, { errors: [m.non_field_error()] });
		let definition: unknown;
		try {
			definition = JSON.parse(String(data.get('definition') ?? ''));
		} catch {
			return fail(400, { errors: [m.non_field_error()] });
		}
		const version = Number(data.get('version'));
		const res = await api(event, `/form-schemas/${module}/`, {
			method: 'PUT',
			json: { definition, version }
		});
		if (res.ok) return { saved: true };
		const body = await readJson<ApiErrors>(res);
		const { fieldErrors, formErrors } = splitErrors(body);
		const errors = [...formErrors, ...Object.values(fieldErrors).flat()];
		if (res.status === 403) errors.push(m.error_403_body());
		return fail(res.status >= 500 ? 502 : res.status, {
			errors: errors.length ? errors : [m.non_field_error()]
		});
	}
};
