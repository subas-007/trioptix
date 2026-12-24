import { error, fail, type RequestEvent } from '@sveltejs/kit';
import { superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { deleteAction, getJson, loadChoices, saveAction } from '#lib/server/crud.ts';
import { getModel, holdsAnywhere } from '#lib/utils/crud.ts';
import { schemaFor } from '#lib/utils/schema.ts';
import type { ApiErrors, ApiObject, Page } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const def = getModel('business-impact-analyses')!;
const rowDef = getModel('asset-assessments')!;

export interface ScaleItem {
	id: number;
	name: string;
	hexcolor: string | null;
}

/** R3-3 business impact analysis: the analysis, and each asset's impact over time. */
export const load: PageServerLoad = async (event) => {
	const id = event.params.id;
	if (!UUID.test(id)) error(404, m.error_404_title());
	const [obj, rowsRes, choices] = await Promise.all([
		getJson<ApiObject>(event, `/business-impact-analyses/${id}/`),
		api(event, `/asset-assessments/?bia=${id}&limit=500`),
		loadChoices(event, def)
	]);
	const rows = rowsRes.ok ? ((await readJson<Page<ApiObject>>(rowsRes))?.results ?? null) : null;
	const rights = (obj.permissions ?? {}) as Record<string, boolean>;
	const perms = event.locals.user!.permissions;
	const canAdd = Boolean(rights.change) && holdsAnywhere(perms, 'add_assetassessment');
	return {
		obj,
		rows,
		choices,
		canRate: Boolean(rights.change) && holdsAnywhere(perms, 'change_assetassessment'),
		canRemove: Boolean(rights.change) && holdsAnywhere(perms, 'delete_assetassessment'),
		createForm: canAdd
			? await superValidate({ bia: id }, zod4(schemaFor(rowDef, 'create')), { errors: false })
			: null,
		title: String(obj.name),
		crumbs: [{ label: def.plural(), href: '/business-impact-analyses' }, { label: String(obj.name) }]
	};
};

async function send(event: RequestEvent, path: string, init: { method: string; json?: unknown }) {
	const res = await api(event, path, init);
	if (res.ok) return { done: true };
	const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
	const text = [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body();
	return fail(res.status >= 500 ? 502 : 400, { actionError: text });
}

export const actions: Actions = {
	delete: (event) => deleteAction(event, def),
	create: (event) => saveAction(event, rowDef, 'create'),
	/** One row's ratings: `p_<seconds>` is an impact index, or -1 for not rated. */
	rate: async (event) => {
		const data = await event.request.formData();
		const row = String(data.get('row') ?? '');
		if (!UUID.test(row)) return fail(400, { actionError: m.non_field_error() });
		const impacts: Record<string, number> = {};
		for (const [key, value] of data.entries()) {
			if (!key.startsWith('p_')) continue;
			const n = Number(value);
			if (Number.isInteger(n) && n >= 0) impacts[key.slice(2)] = n;
		}
		return send(event, `/asset-assessments/${row}/`, { method: 'PATCH', json: { impacts } });
	},
	removeRow: async (event) => {
		const row = String((await event.request.formData()).get('row') ?? '');
		if (!UUID.test(row)) return fail(400, { actionError: m.non_field_error() });
		return send(event, `/asset-assessments/${row}/`, { method: 'DELETE' });
	},
	/** The tolerance and the time points, typed in hours. */
	settings: async (event) => {
		const data = await event.request.formData();
		const raw = String(data.get('tolerance') ?? '');
		const hours = String(data.get('points') ?? '')
			.split(/[\s,;]+/)
			.filter(Boolean)
			.map(Number);
		if (hours.length === 0 || hours.some((h) => !Number.isFinite(h) || h <= 0)) {
			return fail(400, { actionError: m.bia_points_invalid() });
		}
		return send(event, `/business-impact-analyses/${event.params.id}/`, {
			method: 'PATCH',
			json: {
				tolerance: raw === '' ? null : Number(raw),
				time_points: hours.map((h) => Math.round(h * 3600))
			}
		});
	}
};
