import type { RequestEvent } from '@sveltejs/kit';
import { fail } from '@sveltejs/kit';
import { message, setError, superValidate } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { gapSchema, type GapForm, type GapMessage } from '#lib/utils/gap.ts';
import type { ApiErrors, ApiObject } from '#lib/types.ts';
import { api, readJson, splitErrors } from './backend.ts';

const FIELDS: (keyof GapForm)[] = ['name', 'owner', 'eta', 'priority'];

/** The empty gap form, with its own id so it lives beside the page's main form. */
export function gapForm() {
	return superValidate(zod4(gapSchema), { id: 'gap' });
}

/** `POST <path>` (…/create-applied-control/) and map its errors onto the form (FR-CMP-13, FR-RSK-06). */
export async function gapAction(event: RequestEvent, path: string) {
	const form = await superValidate<GapForm, GapMessage>(event.request, zod4(gapSchema), { id: 'gap' });
	if (!form.valid) return fail(400, { gapForm: form });
	const { name, owner, eta, priority } = form.data;
	const json: Record<string, unknown> = { name, owner };
	if (eta) json.eta = eta;
	if (priority) json.priority = Number(priority);
	const res = await api(event, path, { method: 'POST', json });
	if (res.ok) {
		const control = await readJson<ApiObject>(res);
		const label = control ? String(control.name) : name;
		return message(form, { type: 'success', text: m.gap_created(), id: control?.id, str: label });
	}
	const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
	for (const [field, errors] of Object.entries(fieldErrors)) {
		if ((FIELDS as string[]).includes(field)) setError(form, field as never, errors);
		else formErrors.push(...errors);
	}
	if (res.status === 403 && formErrors.length === 0) formErrors.push(m.error_403_body());
	return message(
		form,
		{ type: 'error', text: formErrors.join(' ') || m.non_field_error() },
		{ status: (res.status >= 500 ? 502 : res.status) as 400 }
	);
}
