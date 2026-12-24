import { error, fail, type RequestEvent } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { deleteAction, getJson, loadChoices, loadFormSchema } from '#lib/server/crud.ts';
import { getModel } from '#lib/utils/crud.ts';
import type { ApiErrors, ApiObject, Choice } from '#lib/types.ts';
import { sections, type AuditTreeNode } from '#lib/utils/tree.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const def = getModel('compliance-assessments')!;

async function choices(event: RequestEvent, path: string): Promise<Choice[]> {
	const res = await api(event, `/${path}/`);
	return res.ok ? ((await readJson<Choice[]>(res)) ?? []) : [];
}

export const load: PageServerLoad = async (event) => {
	const id = event.params.id;
	if (!UUID.test(id)) error(404, m.error_404_title());
	const [obj, metricsRes, treeRes, auditChoices, results, statuses, schema] = await Promise.all([
		getJson<ApiObject>(event, `/compliance-assessments/${id}/`),
		api(event, `/compliance-assessments/${id}/metrics/`),
		api(event, `/compliance-assessments/${id}/tree/`),
		loadChoices(event, def),
		choices(event, 'requirement-assessments/result'),
		choices(event, 'requirement-assessments/status'),
		loadFormSchema(event, 'compliance-assessments')
	]);
	const frameworkId = (obj.framework as { id: string }).id;
	const framework = await getJson<ApiObject>(event, `/frameworks/${frameworkId}/`);
	const tree = treeRes.ok ? await readJson<{ children: AuditTreeNode[] }>(treeRes) : null;
	const folderId = (obj.folder as { id: string }).id;
	const assessIds = event.locals.user?.permissions?.change_requirementassessment ?? [];
	return {
		obj,
		schema,
		choices: auditChoices,
		metrics: metricsRes.ok ? await readJson<Record<string, unknown>>(metricsRes) : null,
		sections: tree ? sections(tree.children) : null,
		groups: (framework.implementation_groups_definition as { ref_id: string; name: string }[] | null) ?? [],
		results,
		statuses,
		canAssess: !obj.is_locked && assessIds.includes(folderId),
		canViewAssignments: (event.locals.user?.permissions?.view_requirementassignment ?? []).includes(folderId),
		title: String(obj.name),
		crumbs: [{ label: def.plural(), href: '/compliance-assessments' }, { label: String(obj.name) }]
	};
};

function message(errors: ApiErrors | null): string {
	const { formErrors, fieldErrors } = splitErrors(errors);
	return [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body();
}

async function send(
	event: RequestEvent,
	path: string,
	method: 'POST' | 'PATCH',
	json?: unknown,
	key: 'actionError' | 'resultError' = 'actionError'
) {
	const res = await api(event, path, { method, json });
	if (res.ok) return { done: true };
	return fail(res.status >= 500 ? 502 : res.status, { [key]: message(await readJson<ApiErrors>(res)) });
}

export const actions: Actions = {
	delete: (event) => deleteAction(event, def),
	lock: (event) => send(event, `/compliance-assessments/${event.params.id}/lock/`, 'POST'),
	unlock: (event) => send(event, `/compliance-assessments/${event.params.id}/unlock/`, 'POST'),
	// LG-10: a refusal below 100 % comes back as `doneBlocked`, so the page can offer "done anyway".
	done: async (event) => {
		const force = (await event.request.formData()).get('force') === 'true';
		const res = await api(event, `/compliance-assessments/${event.params.id}/`, {
			method: 'PATCH',
			json: { status: 'done', force }
		});
		if (res.ok) return { done: true };
		const body = await readJson<ApiErrors>(res);
		const status = (body as Record<string, unknown> | null)?.status;
		if (res.status === 400 && Array.isArray(status)) return fail(400, { doneBlocked: status.join(' ') });
		return fail(res.status >= 500 ? 502 : res.status, { actionError: message(body) });
	},
	groups: async (event) => {
		const chosen = (await event.request.formData()).getAll('group').map(String);
		return send(event, `/compliance-assessments/${event.params.id}/`, 'PATCH', {
			selected_implementation_groups: chosen
		});
	},
	result: async (event) => {
		const data = await event.request.formData();
		const id = String(data.get('id') ?? '');
		if (!UUID.test(id)) return fail(400, { resultError: m.non_field_error() });
		// Its refusal shows in the requirements card, beside the row that caused it.
		return send(
			event,
			`/requirement-assessments/${id}/`,
			'PATCH',
			{ result: String(data.get('result') ?? '') },
			'resultError'
		);
	}
};
