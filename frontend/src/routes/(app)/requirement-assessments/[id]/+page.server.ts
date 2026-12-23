import { error, fail } from '@sveltejs/kit';
import { message, setError, superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { domainTrail, getJson } from '#lib/server/crud.ts';
import { uploadAction } from '#lib/server/evidence.ts';
import { gapAction, gapForm } from '#lib/server/gap.ts';
import type { ApiErrors, ApiObject, Choice, Ref } from '#lib/types.ts';
import { requirementSchema, type RequirementForm } from './schema.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const FIELDS = [
	'result',
	'status',
	'is_scored',
	'score',
	'observation',
	'applied_controls',
	'evidences',
	'review_state',
	'review_observation'
];

async function choices(event: Parameters<PageServerLoad>[0], path: string): Promise<Choice[]> {
	const res = await api(event, `/requirement-assessments/${path}/`);
	return res.ok ? ((await readJson<Choice[]>(res)) ?? []) : [];
}

export const load: PageServerLoad = async (event) => {
	if (!UUID.test(event.params.id)) error(404, m.error_404_title());
	const ra = await getJson<ApiObject>(event, `/requirement-assessments/${event.params.id}/`);
	const audit = ra.compliance_assessment as Ref;
	const [node, auditObj, results, statuses, reviewStates, priorities, assignmentStatuses] = await Promise.all(
		[
			getJson<ApiObject>(event, `/requirement-nodes/${(ra.requirement as Ref).id}/`),
			getJson<ApiObject>(event, `/compliance-assessments/${audit.id}/`),
			choices(event, 'result'),
			choices(event, 'status'),
			choices(event, 'review_state'),
			api(event, '/applied-controls/priority/').then(async (r) =>
				r.ok ? ((await readJson<Choice[]>(r)) ?? []) : []
			),
			api(event, '/requirement-assignments/status/').then(async (r) =>
				r.ok ? ((await readJson<Choice[]>(r)) ?? []) : []
			)
		]
	);
	const controls = (ra.applied_controls as Ref[] | undefined) ?? [];
	const evidences = (ra.evidences as Ref[] | undefined) ?? [];
	const values: RequirementForm = {
		result: String(ra.result),
		status: String(ra.status),
		is_scored: Boolean(ra.is_scored),
		score: typeof ra.score === 'number' ? ra.score : null,
		observation: String(ra.observation ?? ''),
		applied_controls: controls.map((c) => c.id),
		evidences: evidences.map((e) => e.id),
		review_state: String(ra.review_state ?? ''),
		review_observation: String(ra.review_observation ?? '')
	};
	const title = [ra.ref_id, ra.name].filter(Boolean).join(' ');
	return {
		ra,
		node,
		audit: {
			id: audit.id,
			name: audit.str,
			is_locked: Boolean(auditObj.is_locked),
			min_score: Number(auditObj.min_score),
			max_score: Number(auditObj.max_score),
			scores_definition: (auditObj.scores_definition as { score: number; name: string }[] | null) ?? []
		},
		results,
		statuses,
		reviewStates,
		assignmentStatuses,
		priorities: priorities.map((p) => ({ value: String(p.value), label: p.label })),
		controls,
		evidences,
		form: await superValidate(values, zod4(requirementSchema), { errors: false }),
		gapForm: await gapForm(),
		title,
		// Domain › Audit › Requirement (UAT-UI-04).
		crumbs: [
			...(await domainTrail(event, auditObj.folder as Ref | null)),
			{ label: audit.str, href: `/compliance-assessments/${audit.id}` },
			{ label: title }
		]
	};
};

export const actions: Actions = {
	gap: (event) => gapAction(event, `/requirement-assessments/${event.params.id}/create-applied-control/`),
	upload: (event) => uploadAction(event, `/requirement-assessments/${event.params.id}/upload-evidence/`),
	save: async (event) => {
		const data = await event.request.formData();
		const form = await superValidate(data, zod4(requirementSchema));
		if (!form.valid) return fail(400, { form });
		const payload: Partial<RequirementForm> = {
			...form.data,
			score: form.data.is_scored ? form.data.score : null
		};
		// LG-04: an assignee sends only what it may change; the API refuses the rest (403).
		if (data.get('assignee_only') === 'true') {
			delete payload.review_state;
			delete payload.review_observation;
		}
		const res = await api(event, `/requirement-assessments/${event.params.id}/`, {
			method: 'PATCH',
			json: payload
		});
		if (res.ok) return message(form, { type: 'success', text: m.updated() });
		const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
		for (const [field, errors] of Object.entries(fieldErrors)) {
			if (FIELDS.includes(field)) setError(form, field as never, errors);
			else formErrors.push(...errors);
		}
		const status = (res.status >= 500 ? 502 : res.status) as 400;
		if (formErrors.length || !Object.keys(fieldErrors).length) {
			return message(form, { type: 'error', text: formErrors.join(' ') || m.error_403_body() }, { status });
		}
		return fail(status, { form });
	}
};
