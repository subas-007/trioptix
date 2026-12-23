import { fail, type RequestEvent } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import type { ApiErrors } from '#lib/types.ts';
import { ACTION_PATH, isTransitionAction } from '#lib/utils/assignments.ts';
import { api, readJson, splitErrors } from './backend.ts';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** One line for a refusal; a blocked submit names the requirements still to assess (FR-ASG-04). */
export function assignmentError(body: ApiErrors | null): string {
	const missing = (body as Record<string, unknown> | null)?.missing;
	if (Array.isArray(missing) && missing.length) return m.asg_missing({ list: missing.join(', ') });
	const { formErrors, fieldErrors } = splitErrors(body);
	return [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body();
}

/** POST one transition (LG-13). Form fields: `id`, `action`, and `notes` for request_changes. */
export async function transitionAction(event: RequestEvent) {
	const data = await event.request.formData();
	const id = String(data.get('id') ?? '');
	const action = String(data.get('action') ?? '');
	if (!UUID.test(id) || !isTransitionAction(action)) {
		return fail(400, { actionError: m.non_field_error(), actionId: id });
	}
	const json = action === 'request_changes' ? { notes: String(data.get('notes') ?? '') } : undefined;
	const res = await api(event, `/requirement-assignments/${id}/${ACTION_PATH[action]}/`, {
		method: 'POST',
		json
	});
	if (res.ok) return { moved: action, actionId: id };
	const status = res.status >= 500 ? 502 : res.status;
	return fail(status, { actionError: assignmentError(await readJson<ApiErrors>(res)), actionId: id });
}
