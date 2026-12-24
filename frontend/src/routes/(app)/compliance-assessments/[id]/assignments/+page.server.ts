import { error, fail } from '@sveltejs/kit';
import { message, setError, superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { assignmentError, transitionAction } from '#lib/server/assignments.ts';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { getJson } from '#lib/server/crud.ts';
import type { Assignment, AssignmentEvent } from '#lib/utils/assignments.ts';
import { sections, type AuditTreeNode } from '#lib/utils/tree.ts';
import type { ApiErrors, ApiObject, Choice, Page, Ref } from '#lib/types.ts';
import { assignmentSchema } from './schema.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const FIELDS = ['assignees', 'teams', 'requirement_assessments'];

export const load: PageServerLoad = async (event) => {
	const id = event.params.id;
	if (!UUID.test(id)) error(404, m.error_404_title());
	const [audit, treeRes, listRes, statusRes] = await Promise.all([
		getJson<ApiObject>(event, `/compliance-assessments/${id}/`),
		api(event, `/compliance-assessments/${id}/tree/`),
		api(event, `/requirement-assignments/?compliance_assessment=${id}&ordering=-created_at&limit=500`),
		api(event, '/requirement-assignments/status/')
	]);
	const listed = listRes.ok ? ((await readJson<Page<Assignment>>(listRes))?.results ?? null) : null;
	// Each card needs its own rights (valid transitions, §11.3 item 4) and its history.
	const cards = listed
		? await Promise.all(
				listed.map(async (row) => {
					const [detail, events] = await Promise.all([
						api(event, `/requirement-assignments/${row.id}/`),
						api(event, `/requirement-assignments/${row.id}/events/`)
					]);
					return {
						assignment: (detail.ok ? await readJson<Assignment>(detail) : null) ?? row,
						events: events.ok ? await readJson<AssignmentEvent[]>(events) : null
					};
				})
			)
		: null;
	const tree = treeRes.ok ? await readJson<{ children: AuditTreeNode[] }>(treeRes) : null;
	const folderId = (audit.folder as Ref).id;
	const perms = event.locals.user?.permissions ?? {};
	const name = String(audit.name);
	return {
		audit: { id, name, is_locked: Boolean(audit.is_locked), folder: (audit.folder as Ref).id },
		cards,
		sections: tree ? sections(tree.children) : null,
		statuses: statusRes.ok ? ((await readJson<Choice[]>(statusRes)) ?? []) : [],
		canCreate: (perms.add_requirementassignment ?? []).includes(folderId),
		canTransition: (perms.transition_requirementassignment ?? []).includes(folderId),
		form: await superValidate(zod4(assignmentSchema), { errors: false }),
		title: m.asg_page_title({ name }),
		crumbs: [
			{ label: m.model_complianceassessment_plural(), href: '/compliance-assessments' },
			{ label: name, href: `/compliance-assessments/${id}` },
			{ label: m.asg_title() }
		]
	};
};

export const actions: Actions = {
	create: async (event) => {
		const form = await superValidate(event.request, zod4(assignmentSchema));
		if (!form.valid) return fail(400, { form });
		const res = await api(event, '/requirement-assignments/', {
			method: 'POST',
			json: { compliance_assessment: event.params.id, ...form.data }
		});
		if (res.ok) return message(form, { type: 'success', text: m.asg_created() });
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
	},
	transition: (event) => transitionAction(event),
	// "Start all drafts" (§11.3 item 4): one call each; the first refusal is reported.
	startAll: async (event) => {
		const ids = (await event.request.formData())
			.getAll('id')
			.map(String)
			.filter((v) => UUID.test(v));
		let started = 0;
		for (const id of ids) {
			const res = await api(event, `/requirement-assignments/${id}/start/`, { method: 'POST' });
			if (!res.ok) {
				const status = res.status >= 500 ? 502 : res.status;
				return fail(status, {
					actionError: `${m.asg_started({ count: started })} ${assignmentError(await readJson<ApiErrors>(res))}`
				});
			}
			started += 1;
		}
		return { startedAll: started };
	},
	delete: async (event) => {
		const id = String((await event.request.formData()).get('id') ?? '');
		if (!UUID.test(id)) return fail(400, { actionError: m.non_field_error(), actionId: id });
		const res = await api(event, `/requirement-assignments/${id}/`, { method: 'DELETE' });
		if (res.ok) return { deleted: id };
		const status = res.status >= 500 ? 502 : res.status;
		return fail(status, { actionError: assignmentError(await readJson<ApiErrors>(res)), actionId: id });
	}
};
