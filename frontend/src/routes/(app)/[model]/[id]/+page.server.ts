import { error, fail, redirect, type RequestEvent } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import {
	deleteAction,
	domainTrail,
	effectiveModel,
	getJson,
	loadChoices,
	modelOr404
} from '#lib/server/crud.ts';
import { uploadAction } from '#lib/server/evidence.ts';
import { labelOf } from '#lib/utils/crud.ts';
import type { ApiErrors, ApiObject, Choice, Page, Ref } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

const TIMELINE_TYPES = 'timeline-entries/entry_type';
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const load: PageServerLoad = async (event) => {
	const { def, schema } = await effectiveModel(event, event.params.model);
	if (!UUID.test(event.params.id)) error(404, m.error_404_title());
	const [obj, choices] = await Promise.all([
		getJson<ApiObject>(event, `/${def.endpoint}/${event.params.id}/`),
		loadChoices(event, def)
	]);
	// Rows managed on another page (assignments, on their audit) have no detail page of their own.
	if (def.openAt) redirect(303, def.openAt(obj));
	const name = labelOf(def, obj);
	// Frameworks show their requirement tree (FR-LIB-09); a failure leaves the rest of the page usable.
	let tree: { children: unknown[] } | null = null;
	let treeError: string | null = null;
	if (def.tree) {
		const res = await api(event, `/${def.endpoint}/${event.params.id}/tree/`);
		if (res.ok) tree = await readJson<{ children: unknown[] }>(res);
		else treeError = m.load_failed();
	}
	// Related tables (Spec §11.2): each loads on its own; a failure shows in that table only.
	// A table from a module that is switched off (FR-PLT-04) is left out, not shown as failed.
	const { flags } = await event.parent();
	const related = await Promise.all(
		(def.related ?? [])
			.filter((rel) => !rel.flag || flags[rel.flag] !== false)
			.map(async (rel) => {
				const res = await api(event, `/${rel.endpoint}/?${rel.param}=${event.params.id}&limit=100`);
				const page = res.ok ? await readJson<Page<ApiObject>>(res) : null;
				return { id: rel.id, rows: page?.results ?? [], count: page?.count ?? 0, failed: !res.ok };
			})
	);
	const relatedChoiceKeys = new Set(
		(def.related ?? []).flatMap((rel) => rel.columns.map((c) => c.choices).filter(Boolean) as string[])
	);
	for (const key of relatedChoiceKeys) {
		if (choices[key]) continue;
		const res = await api(event, `/${key}/`);
		choices[key] = res.ok ? ((await readJson<Choice[]>(res)) ?? []) : [];
	}
	// Evidences: their revisions, newest first (FR-EVD-02).
	let revisions: ApiObject[] = [];
	let revisionsFailed = false;
	if (def.revisions) {
		const res = await api(event, `/evidence-revisions/?evidence=${event.params.id}&limit=200`);
		revisions = res.ok ? ((await readJson<Page<ApiObject>>(res))?.results ?? []) : [];
		revisionsFailed = !res.ok;
	}
	// R2-6: upload links for this evidence, for whoever may make them.
	const evidenceFolder = (obj.folder as Ref | null)?.id ?? '';
	const canRequest =
		Boolean(def.revisions) &&
		(event.locals.user?.permissions?.add_evidencerequest ?? []).includes(evidenceFolder);
	let requests: ApiObject[] = [];
	if (def.revisions && canRequest) {
		const res = await api(event, `/evidence-requests/?evidence=${event.params.id}&limit=100`);
		requests = res.ok ? ((await readJson<Page<ApiObject>>(res))?.results ?? []) : [];
	}
	// Incidents: their timeline, newest first; a failure shows in that section only.
	let timeline: ApiObject[] = [];
	let timelineFailed = false;
	if (def.timeline) {
		const res = await api(event, `/${def.endpoint}/${event.params.id}/timeline/`);
		timeline = res.ok ? ((await readJson<ApiObject[]>(res)) ?? []) : [];
		timelineFailed = !res.ok;
		if (!choices[TIMELINE_TYPES]) {
			const types = await api(event, `/${TIMELINE_TYPES}/`);
			choices[TIMELINE_TYPES] = types.ok ? ((await readJson<Choice[]>(types)) ?? []) : [];
		}
	}
	return {
		urlModel: def.urlModel,
		timeline,
		timelineFailed,
		schema,
		obj,
		choices,
		related,
		revisions,
		revisionsFailed,
		requests,
		canRequest,
		tree,
		treeError,
		title: name,
		// A nested domain shows where it sits: Domains › Finance › Payroll.
		crumbs: [
			{ label: def.plural(), href: `/${def.urlModel}` },
			...(def.urlModel === 'folders' ? await domainTrail(event, obj.parent_folder as Ref | null) : []),
			{ label: name }
		]
	};
};

async function post(event: RequestEvent, path: string, json?: unknown) {
	const res = await api(event, path, { method: 'POST', json });
	if (res.ok) return { done: true };
	const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
	const text = [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body();
	return fail(res.status >= 500 ? 502 : res.status, { actionError: text });
}

export const actions: Actions = {
	delete: (event) => deleteAction(event, modelOr404(event.params.model)),
	deactivate: (event) => post(event, `/users/${event.params.id}/deactivate/`),
	activate: (event) => post(event, `/users/${event.params.id}/activate/`),
	// R3-1: an administrator removes a user's second factors (a lost phone or key).
	resetTwoFactor: (event) => post(event, `/users/${event.params.id}/reset-two-factor/`),
	revision: (event) => uploadAction(event, '/evidence-revisions/', { evidence: event.params.id }),
	duplicate: async (event) => {
		const def = modelOr404(event.params.model);
		if (!def.duplicate) error(404, m.error_404_title());
		const res = await api(event, `/${def.endpoint}/${event.params.id}/duplicate/`, { method: 'POST' });
		const body = await readJson<ApiObject & ApiErrors>(res);
		if (res.ok && body?.id) redirect(303, `/${def.urlModel}/${String(body.id)}`);
		const { formErrors, fieldErrors } = splitErrors((body ?? {}) as ApiErrors);
		const text = [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body();
		return fail(res.status >= 500 ? 502 : res.status, { actionError: text });
	},
	// Release 2 workflow actions (submit, accept, approve…): only those the model lists.
	workflow: async (event) => {
		const def = modelOr404(event.params.model);
		const data = await event.request.formData();
		const name = String(data.get('action') ?? '');
		const step = def.workflow?.[name];
		if (!step) error(404, m.error_404_title());
		const justification = String(data.get('justification') ?? '').trim();
		if (step.note && !justification) return fail(400, { actionError: m.wf_note_required() });
		return post(
			event,
			`/${def.endpoint}/${event.params.id}/${name}/`,
			step.note ? { justification } : undefined
		);
	},
	timeline: async (event) => {
		const def = modelOr404(event.params.model);
		if (!def.timeline) error(404, m.error_404_title());
		const data = await event.request.formData();
		const entry = String(data.get('entry') ?? '').trim();
		if (!entry) return fail(400, { timelineErrors: { entry: [m.required()] } as Record<string, string[]> });
		const res = await api(event, `/${def.endpoint}/${event.params.id}/timeline/`, {
			method: 'POST',
			json: {
				entry,
				entry_type: String(data.get('entry_type') || 'observation'),
				observation: String(data.get('observation') ?? '').trim()
			}
		});
		if (res.ok) return { timelineAdded: true };
		const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
		if (Object.keys(fieldErrors).length) return fail(400, { timelineErrors: fieldErrors });
		return fail(res.status >= 500 ? 502 : res.status, {
			actionError: formErrors.join(' ') || m.error_403_body()
		});
	},
	requestLink: async (event) => {
		const data = await event.request.formData();
		const email = String(data.get('recipient_email') ?? '').trim();
		const res = await api(event, '/evidence-requests/', {
			method: 'POST',
			json: {
				evidence: event.params.id,
				recipient_email: email,
				note: String(data.get('note') ?? '').trim(),
				days: Number(data.get('days') || 7),
				max_uploads: Number(data.get('max_uploads') || 5)
			}
		});
		const body = await readJson<ApiErrors & { upload_url?: string; emailed?: boolean }>(res);
		if (res.ok && body?.upload_url)
			return { requestLink: body.upload_url, requestEmailed: Boolean(body.emailed), email };
		const { formErrors, fieldErrors } = splitErrors(body);
		return fail(res.status >= 500 ? 502 : 400, {
			requestErrors: fieldErrors,
			requestError: formErrors.join(' ') || (Object.keys(fieldErrors).length ? '' : m.error_403_body())
		});
	},
	revokeLink: async (event) => {
		const id = String((await event.request.formData()).get('id') ?? '');
		if (!UUID.test(id)) return fail(400, { actionError: m.non_field_error() });
		return post(event, `/evidence-requests/${id}/revoke/`);
	},
	members: async (event) => {
		const data = await event.request.formData();
		const add = data.getAll('add').map(String).filter(Boolean);
		const remove = data.getAll('remove').map(String).filter(Boolean);
		return post(event, `/user-groups/${event.params.id}/members/`, { add, remove });
	}
};
