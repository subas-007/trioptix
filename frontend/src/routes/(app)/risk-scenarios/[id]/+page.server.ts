import { error, fail } from '@sveltejs/kit';
import { message, setError, superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { deleteAction, getJson, loadChoices } from '#lib/server/crud.ts';
import { gapAction, gapForm } from '#lib/server/gap.ts';
import { getModel } from '#lib/utils/crud.ts';
import {
	fairPayload,
	fairSchema,
	fairValues,
	readableError,
	type FairAnalysis,
	type FairForm,
	type FairMessage,
	type FairSummary
} from '#lib/utils/fair.ts';
import type { MatrixDefinition } from '#lib/components/RiskMatrixGrid.svelte';
import type { ApiErrors, ApiObject, Choice, Ref } from '#lib/types.ts';
import { scenarioPayload, scenarioSchema, type ScenarioForm } from './schema.ts';
import type { Actions, PageServerLoad } from './$types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const def = getModel('risk-scenarios')!;
const EXTRA_CHOICES = ['risk-scenarios/strength_of_knowledge', 'risk-scenarios/qualifications'];
const REFS = [
	'assets',
	'threats',
	'vulnerabilities',
	'existing_applied_controls',
	'applied_controls',
	'owner'
] as const;

export const load: PageServerLoad = async (event) => {
	if (!UUID.test(event.params.id)) error(404, m.error_404_title());
	const scenario = await getJson<ApiObject>(event, `/risk-scenarios/${event.params.id}/`);
	const assessment = scenario.risk_assessment as Ref;
	const [assessmentObj, matrixRes, choices, extra, priorities, fairSummary] = await Promise.all([
		getJson<ApiObject>(event, `/risk-assessments/${assessment.id}/`),
		api(event, `/risk-assessments/${assessment.id}/matrix/`),
		loadChoices(event, def),
		Promise.all(
			EXTRA_CHOICES.map(async (key) => {
				const r = await api(event, `/${key}/`);
				return [key, r.ok ? ((await readJson<Choice[]>(r)) ?? []) : []] as const;
			})
		),
		api(event, '/applied-controls/priority/').then(async (r) =>
			r.ok ? ((await readJson<Choice[]>(r)) ?? []) : []
		),
		// for the workspace currency, before this scenario has an analysis of its own
		api(event, `/risk-assessments/${assessment.id}/fair-summary/`).then(async (r) =>
			r.ok ? await readJson<FairSummary>(r) : null
		)
	]);
	const fair = (scenario.fair as FairAnalysis | null | undefined) ?? null;
	const matrix = matrixRes.ok ? await readJson<{ definition: MatrixDefinition }>(matrixRes) : null;
	const refs: Record<string, string> = {};
	const linked = {} as Record<(typeof REFS)[number], string[]>;
	for (const key of REFS) {
		const list = (scenario[key] as Ref[] | undefined) ?? [];
		linked[key] = list.map((r) => r.id);
		for (const r of list) refs[r.id] = r.str;
	}
	const values: ScenarioForm = {
		name: String(scenario.name ?? ''),
		description: String(scenario.description ?? ''),
		...linked,
		inherent_proba: String(scenario.inherent_proba),
		inherent_impact: String(scenario.inherent_impact),
		current_proba: String(scenario.current_proba),
		current_impact: String(scenario.current_impact),
		residual_proba: String(scenario.residual_proba),
		residual_impact: String(scenario.residual_impact),
		treatment: String(scenario.treatment ?? 'open'),
		strength_of_knowledge: String(scenario.strength_of_knowledge ?? -1),
		justification: String(scenario.justification ?? ''),
		target_treatment_date: String(scenario.target_treatment_date ?? ''),
		qualifications: ((scenario.qualifications as string[] | undefined) ?? []).map(String)
	};
	const title = [scenario.ref_id, scenario.name].filter(Boolean).join(' ');
	return {
		scenario,
		assessment: { id: assessment.id, name: assessment.str, is_locked: Boolean(assessmentObj.is_locked) },
		definition: matrix?.definition ?? null,
		choices: { ...choices, ...Object.fromEntries(extra) },
		priorities: priorities.map((p) => ({ value: String(p.value), label: p.label })),
		refs,
		form: await superValidate(values, zod4(scenarioSchema), { errors: false }),
		gapForm: await gapForm(),
		fair,
		currency: fair?.currency ?? fairSummary?.currency ?? '',
		fairForm: await superValidate<FairForm, FairMessage>(fairValues(fair), zod4(fairSchema), {
			id: 'fair',
			errors: false
		}),
		title,
		crumbs: [
			{ label: m.model_riskassessment_plural(), href: '/risk-assessments' },
			{ label: assessment.str, href: `/risk-assessments/${assessment.id}` },
			{ label: title }
		]
	};
};

const FIELDS = new Set<string>(Object.keys(scenarioSchema.shape));

export const actions: Actions = {
	delete: (event) => deleteAction(event, def),
	gap: (event) => gapAction(event, `/risk-scenarios/${event.params.id}/create-applied-control/`),
	fair: async (event) => {
		const form = await superValidate<FairForm, FairMessage>(event.request, zod4(fairSchema), { id: 'fair' });
		if (!form.valid) return fail(400, { fairForm: form });
		const res = await api(event, `/risk-scenarios/${event.params.id}/fair/`, {
			method: 'PUT',
			json: fairPayload(form.data)
		});
		if (res.ok) {
			const saved = await readJson<ApiObject>(res);
			const fair = (saved?.fair as FairAnalysis | null | undefined) ?? null;
			return message(form, { type: 'success', text: m.fair_saved(), fair });
		}
		const body = await readJson<ApiErrors & { errors?: string[] }>(res);
		const listed = Array.isArray(body?.errors) ? body.errors.map(readableError) : [];
		const { formErrors } = splitErrors(body);
		const text =
			[...listed, ...formErrors].join(' ') || (res.status === 403 ? m.error_403_body() : m.non_field_error());
		return message(form, { type: 'error', text }, { status: (res.status >= 500 ? 502 : res.status) as 400 });
	},
	save: async (event) => {
		const form = await superValidate(event.request, zod4(scenarioSchema));
		if (!form.valid) return fail(400, { form });
		const res = await api(event, `/risk-scenarios/${event.params.id}/`, {
			method: 'PATCH',
			json: scenarioPayload(form.data)
		});
		if (res.ok) {
			const saved = await readJson<ApiObject>(res);
			const warned = ((saved?.warnings as string[] | undefined) ?? []).length > 0;
			return message(form, { type: 'success', text: warned ? m.rs_saved_with_warning() : m.updated() });
		}
		const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
		for (const [field, errors] of Object.entries(fieldErrors)) {
			if (FIELDS.has(field)) setError(form, field as never, errors);
			else formErrors.push(...errors);
		}
		const status = (res.status >= 500 ? 502 : res.status) as 400;
		if (formErrors.length || !Object.keys(fieldErrors).length) {
			return message(form, { type: 'error', text: formErrors.join(' ') || m.error_403_body() }, { status });
		}
		return fail(status, { form });
	}
};
