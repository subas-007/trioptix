import { error, fail, type RequestEvent } from '@sveltejs/kit';
import { superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { deleteAction, getJson, loadChoices, loadFormSchema, saveAction } from '#lib/server/crud.ts';
import { loadReviews, reviewAction } from '#lib/server/reviews.ts';
import { applySchema } from '#lib/utils/formSchema.ts';
import { getModel, holdsAnywhere } from '#lib/utils/crud.ts';
import { schemaFor } from '#lib/utils/schema.ts';
import type { ApiErrors, ApiObject, Page } from '#lib/types.ts';
import type { MatrixDefinition } from '#lib/components/RiskMatrixGrid.svelte';
import type { FairSummary } from '#lib/utils/fair.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const def = getModel('risk-assessments')!;
const scenarioDef = getModel('risk-scenarios')!;

export interface MatrixCell {
	probability: number;
	impact: number;
	level: number;
	current: string[];
	residual: string[];
}

export interface AssessmentMatrix {
	definition: MatrixDefinition;
	risk_tolerance: number | null;
	cells: MatrixCell[];
	unrated: { current: string[]; residual: string[] };
}

export const load: PageServerLoad = async (event) => {
	const id = event.params.id;
	if (!UUID.test(id)) error(404, m.error_404_title());
	const [obj, matrixRes, scenariosRes, choices, scenarioChoices, schema, scenarioSchema, fairRes, reviews] =
		await Promise.all([
			getJson<ApiObject>(event, `/risk-assessments/${id}/`),
			api(event, `/risk-assessments/${id}/matrix/`),
			api(event, `/risk-scenarios/?risk_assessment=${id}&ordering=created_at&limit=500`),
			loadChoices(event, def),
			loadChoices(event, scenarioDef),
			loadFormSchema(event, 'risk-assessments'),
			loadFormSchema(event, 'risk-scenarios'),
			api(event, `/risk-assessments/${id}/fair-summary/`),
			loadReviews(event, 'risk-assessment-reviews', 'risk_assessment', id)
		]);
	const scenarios = scenariosRes.ok ? await readJson<Page<ApiObject>>(scenariosRes) : null;
	const rights = (obj.permissions ?? {}) as Record<string, boolean>;
	const canAdd =
		Boolean(rights.add_scenario) && holdsAnywhere(event.locals.user!.permissions, 'add_riskscenario');
	return {
		obj,
		choices: { ...choices, ...scenarioChoices },
		matrix: matrixRes.ok ? await readJson<AssessmentMatrix>(matrixRes) : null,
		scenarios: scenarios?.results ?? null,
		fair: fairRes.ok ? await readJson<FairSummary>(fairRes) : null,
		...reviews,
		canAdd,
		schema,
		scenarioSchema,
		createForm: canAdd
			? await superValidate(
					{ risk_assessment: id },
					zod4(schemaFor(applySchema(scenarioDef, scenarioSchema), 'create')),
					{
						errors: false
					}
				)
			: null,
		title: String(obj.name),
		crumbs: [{ label: def.plural(), href: '/risk-assessments' }, { label: String(obj.name) }]
	};
};

async function send(event: RequestEvent, path: string) {
	const res = await api(event, path, { method: 'POST' });
	if (res.ok) return { done: true };
	const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
	const text = [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body();
	return fail(res.status >= 500 ? 502 : res.status, { actionError: text });
}

export const actions: Actions = {
	delete: (event) => deleteAction(event, def),
	lock: (event) => send(event, `/risk-assessments/${event.params.id}/lock/`),
	unlock: (event) => send(event, `/risk-assessments/${event.params.id}/unlock/`),
	review: (event) => reviewAction(event, 'risk-assessment-reviews'),
	create: async (event) =>
		saveAction(event, applySchema(scenarioDef, await loadFormSchema(event, 'risk-scenarios')), 'create')
};
