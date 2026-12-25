import { error, fail, type RequestEvent } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { deleteAction, getJson, loadChoices, loadFormSchema } from '#lib/server/crud.ts';
import { getModel } from '#lib/utils/crud.ts';
import type { ApiErrors, ApiObject, Choice, Page } from '#lib/types.ts';
import { sections, type AuditTreeNode } from '#lib/utils/tree.ts';
import type { Actions, PageServerLoad } from './$types';

export interface InferSource {
	id: string;
	str: string;
	framework_str: string;
	perimeter_str: string;
	status: string;
	mapping_sets: string[];
}

export interface InferOutcome {
	mapping_sets: string[];
	changes: { requirement_assessment: string; ref_id: string; name: string; from: string; to: string }[];
	kept_manual: number;
	applied: boolean;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const def = getModel('compliance-assessments')!;
/** The API's refusal of `done` while reviewers have not all validated (core.reviews). */
const REVIEW_WAIT = 'Every reviewer must validate';

async function choices(event: RequestEvent, path: string): Promise<Choice[]> {
	const res = await api(event, `/${path}/`);
	return res.ok ? ((await readJson<Choice[]>(res)) ?? []) : [];
}

export const load: PageServerLoad = async (event) => {
	const id = event.params.id;
	if (!UUID.test(id)) error(404, m.error_404_title());
	const [obj, metricsRes, treeRes, auditChoices, results, statuses, schema, reviewsRes, reviewStates] =
		await Promise.all([
			getJson<ApiObject>(event, `/compliance-assessments/${id}/`),
			api(event, `/compliance-assessments/${id}/metrics/`),
			api(event, `/compliance-assessments/${id}/tree/`),
			loadChoices(event, def),
			choices(event, 'requirement-assessments/result'),
			choices(event, 'requirement-assessments/status'),
			loadFormSchema(event, 'compliance-assessments'),
			api(event, `/compliance-assessment-reviews/?compliance_assessment=${id}&limit=100`),
			choices(event, 'compliance-assessment-reviews/state')
		]);
	// R2-4: the reviewers' verdicts, newest first; each says what its user may do with it.
	const reviewsPage = reviewsRes.ok ? await readJson<Page<ApiObject>>(reviewsRes) : null;
	const mine = (reviewsPage?.results ?? []).filter(
		(r) => (r.reviewer as { id: string } | null)?.id === event.locals.user?.id
	);
	const myReview = await Promise.all(
		mine.map((r) => getJson<ApiObject>(event, `/compliance-assessment-reviews/${String(r.id)}/`))
	).then(
		(list) =>
			list.find(
				(r) =>
					(((r.permissions as Record<string, unknown> | undefined)?.actions as string[] | undefined) ?? [])
						.length
			) ?? null
	);
	const frameworkId = (obj.framework as { id: string }).id;
	const framework = await getJson<ApiObject>(event, `/frameworks/${frameworkId}/`);
	const tree = treeRes.ok ? await readJson<{ children: AuditTreeNode[] }>(treeRes) : null;
	const folderId = (obj.folder as { id: string }).id;
	const assessIds = event.locals.user?.permissions?.change_requirementassessment ?? [];
	const canAssess = !obj.is_locked && assessIds.includes(folderId);
	// R2-5: audits this one can take results from (same framework, or linked by a mapping set).
	const sourcesRes = canAssess ? await api(event, `/compliance-assessments/${id}/infer-sources/`) : null;
	// R3-2: read-only links for external auditors, for whoever may see or share them.
	const canShare = (event.locals.user?.permissions?.add_auditshare ?? []).includes(folderId);
	const canSeeShares = canShare || (event.locals.user?.permissions?.view_auditshare ?? []).includes(folderId);
	const sharesRes = canSeeShares
		? await api(event, `/audit-shares/?compliance_assessment=${id}&limit=100`)
		: null;
	return {
		obj,
		schema,
		choices: auditChoices,
		metrics: metricsRes.ok ? await readJson<Record<string, unknown>>(metricsRes) : null,
		sections: tree ? sections(tree.children) : null,
		groups: (framework.implementation_groups_definition as { ref_id: string; name: string }[] | null) ?? [],
		results,
		statuses,
		reviews: reviewsPage?.results ?? [],
		reviewsFailed: !reviewsRes.ok,
		reviewStates,
		myReview: myReview ? { id: String(myReview.id) } : null,
		canAssess,
		inferSources: sourcesRes?.ok ? ((await readJson<InferSource[]>(sourcesRes)) ?? []) : [],
		canViewAssignments: (event.locals.user?.permissions?.view_requirementassignment ?? []).includes(folderId),
		canShare,
		canSeeShares,
		shares: sharesRes?.ok ? ((await readJson<Page<ApiObject>>(sharesRes))?.results ?? []) : [],
		sharesFailed: Boolean(sharesRes && !sharesRes.ok),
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
		// R2-4: waiting for reviewers cannot be overridden, so it is not offered as "done anyway".
		const waiting = Array.isArray(status) && status.some((s) => String(s).startsWith(REVIEW_WAIT));
		if (res.status === 400 && Array.isArray(status) && !waiting) {
			return fail(400, { doneBlocked: status.join(' ') });
		}
		return fail(res.status >= 500 ? 502 : res.status, { actionError: message(body) });
	},
	// R3-2: share the audit read-only with an external auditor; the link is shown once.
	share: async (event) => {
		const data = await event.request.formData();
		const res = await api(event, '/audit-shares/', {
			method: 'POST',
			json: {
				compliance_assessment: event.params.id,
				recipient_name: String(data.get('recipient_name') ?? '').trim(),
				recipient_email: String(data.get('recipient_email') ?? '').trim(),
				note: String(data.get('note') ?? '').trim(),
				include_evidence: data.get('include_evidence') === 'on',
				days: Number(data.get('days') || 14)
			}
		});
		const body = await readJson<ApiErrors & { link?: string; emailed?: boolean }>(res);
		if (res.ok && body?.link) return { shareLink: body.link, shareEmailed: Boolean(body.emailed) };
		const { formErrors, fieldErrors } = splitErrors(body);
		return fail(res.status >= 500 ? 502 : 400, {
			shareErrors: fieldErrors,
			shareError: formErrors.join(' ') || (Object.keys(fieldErrors).length ? '' : m.error_403_body())
		});
	},
	unshare: async (event) => {
		const id = String((await event.request.formData()).get('id') ?? '');
		if (!/^[0-9a-f-]{36}$/i.test(id)) return fail(400, { actionError: m.non_field_error() });
		return send(event, `/audit-shares/${id}/revoke/`, 'POST');
	},
	review: async (event) => {
		const data = await event.request.formData();
		const id = String(data.get('id') ?? '');
		const verdict = String(data.get('verdict') ?? '');
		if (!UUID.test(id) || !['validate', 'request-changes'].includes(verdict)) {
			return fail(400, { actionError: m.non_field_error() });
		}
		const observation = String(data.get('observation') ?? '').trim();
		if (verdict === 'request-changes' && !observation) {
			return fail(400, { reviewError: m.rv_note_required() });
		}
		const res = await api(event, `/compliance-assessment-reviews/${id}/${verdict}/`, {
			method: 'POST',
			json: { observation }
		});
		if (res.ok) return { reviewed: true };
		return fail(res.status >= 500 ? 502 : res.status, {
			reviewError: message(await readJson<ApiErrors>(res))
		});
	},
	infer: async (event) => {
		const data = await event.request.formData();
		const source = String(data.get('source') ?? '');
		if (!UUID.test(source)) return fail(400, { inferError: m.infer_choose_source() });
		const res = await api(event, `/compliance-assessments/${event.params.id}/infer/`, {
			method: 'POST',
			json: { source, dry_run: data.get('dry') === 'true' }
		});
		if (!res.ok) {
			return fail(res.status >= 500 ? 502 : res.status, {
				inferError: message(await readJson<ApiErrors>(res))
			});
		}
		return { inferOutcome: await readJson<InferOutcome>(res) };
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
