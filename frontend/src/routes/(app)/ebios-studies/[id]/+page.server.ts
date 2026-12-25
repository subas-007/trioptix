import { error, fail, type RequestEvent } from '@sveltejs/kit';
import { superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { deleteAction, getJson, loadChoices, saveAction } from '#lib/server/crud.ts';
import { getModel, holdsAnywhere } from '#lib/utils/crud.ts';
import { PARTS, type PartKey } from '#lib/utils/ebios.ts';
import { schemaFor } from '#lib/utils/schema.ts';
import type { ApiErrors, ApiObject, Page } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const def = getModel('ebios-studies')!;

/** Ratings set on this page, on the study matrix's scales. */
const RATED: Record<string, string> = { 'feared-events': 'gravity', 'operational-scenarios': 'likelihood' };

/** R3-3 EBIOS RM study: the five workshops on one page. */
export const load: PageServerLoad = async (event) => {
	const id = event.params.id;
	if (!UUID.test(id)) error(404, m.error_404_title());
	const perms = event.locals.user!.permissions;
	const [obj, lists, choiceSets] = await Promise.all([
		getJson<ApiObject>(event, `/ebios-studies/${id}/`),
		Promise.all(
			PARTS.map(async (p) => {
				const res = await api(event, `/${p.urlModel}/?study=${id}&ordering=ref_id&limit=500`);
				return res.ok ? ((await readJson<Page<ApiObject>>(res))?.results ?? null) : null;
			})
		),
		Promise.all([def, ...PARTS.map((p) => getModel(p.urlModel)!)].map((d) => loadChoices(event, d)))
	]);
	const rights = (obj.permissions ?? {}) as Record<string, boolean>;
	const forms = await Promise.all(
		PARTS.map(async (p) =>
			rights.change && holdsAnywhere(perms, `add_${p.model}`)
				? await superValidate({ study: id }, zod4(schemaFor(getModel(p.urlModel)!, 'create')), {
						errors: false
					})
				: null
		)
	);
	return {
		obj,
		parts: Object.fromEntries(PARTS.map((p, i) => [p.key, lists[i]])) as Record<PartKey, ApiObject[] | null>,
		createForms: Object.fromEntries(PARTS.map((p, i) => [p.key, forms[i]])) as Record<
			PartKey,
			(typeof forms)[number]
		>,
		choices: Object.assign({}, ...choiceSets),
		canRate: Boolean(rights.change),
		title: String(obj.name),
		crumbs: [{ label: def.plural(), href: '/ebios-studies' }, { label: String(obj.name) }]
	};
};

function apiError(body: ApiErrors | null, status: number) {
	const { formErrors, fieldErrors } = splitErrors(body);
	const text = [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body();
	return fail(status >= 500 ? 502 : 400, { actionError: text });
}

export const actions: Actions = {
	delete: (event) => deleteAction(event, def),
	...Object.fromEntries(
		PARTS.map((p) => [
			`create_${p.key}`,
			(event: RequestEvent) => saveAction(event, getModel(p.urlModel)!, 'create')
		])
	),
	/** A severity (feared events) or likelihood (operational scenarios): an index, or -1. */
	rate: async (event) => {
		const data = await event.request.formData();
		const part = String(data.get('part') ?? '');
		const row = String(data.get('row') ?? '');
		const value = Number(data.get('value'));
		const field = RATED[part];
		if (!field || !UUID.test(row) || !Number.isInteger(value)) {
			return fail(400, { actionError: m.non_field_error() });
		}
		const res = await api(event, `/${part}/${row}/`, { method: 'PATCH', json: { [field]: value } });
		return res.ok ? { rated: true } : apiError(await readJson<ApiErrors>(res), res.status);
	},
	/** Workshop 5: create or update the study's risk assessment. */
	treat: async (event) => {
		const res = await api(event, `/ebios-studies/${event.params.id}/risk-assessment/`, { method: 'POST' });
		if (!res.ok) return apiError(await readJson<ApiErrors>(res), res.status);
		const body = await readJson<{ created: number; updated: number }>(res);
		return { treated: true, created: body?.created ?? 0, updated: body?.updated ?? 0 };
	}
};
