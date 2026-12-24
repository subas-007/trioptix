/** R3-2: someone without an account answers a questionnaire sent by link (also the vendor portal). */
import { error, fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { backend, readJson, splitErrors } from '#lib/server/backend.ts';
import type { Answers, Question } from '#lib/components/QuestionAnswers.svelte';
import type { ApiErrors } from '#lib/types.ts';
import type { Actions, PageServerLoad, RequestEvent } from './$types';

export interface LinkForm {
	title: string;
	intro: string;
	note: string;
	sent_by: string;
	recipient_name: string;
	expires_at: string;
	questions: Question[];
	answers: Answers;
	status: 'sent' | 'draft' | 'submitted' | 'returned';
	editable: boolean;
	return_note: string;
	submitted_by: string;
	submitted_at: string | null;
	files: { id: string; filename: string; size: number }[];
	max_files: number;
	max_size_mb: number;
}

async function call(
	event: RequestEvent | Parameters<PageServerLoad>[0],
	path: string,
	init: Record<string, unknown>
) {
	try {
		return await backend(null, `/questionnaire-link/${path}`, { method: 'POST', ...init }, event.fetch);
	} catch {
		return null;
	}
}

export const load: PageServerLoad = async (event) => {
	const res = await call(event, '', { json: { token: event.params.token } });
	if (res === null || res.status >= 500) error(503, m.server_unreachable());
	const link = res.ok ? await readJson<LinkForm>(res) : null;
	return { link, title: link?.title ?? m.link_invalid() };
};

/** The API's answer for a write: the form again, or a message for the page. */
async function answer(res: Response | null, extra: Record<string, unknown> = {}) {
	if (res === null) return fail(502, { formError: m.server_unreachable(), ...extra });
	if (res.status === 404) return fail(404, { formError: m.qp_link_gone(), ...extra });
	if (res.ok) return { saved: true, ...extra };
	const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
	return fail(res.status === 429 ? 429 : 400, {
		formError: [...formErrors, ...(fieldErrors.answers ?? []), ...(fieldErrors.token ?? [])].join(' ') || '',
		fields: fieldErrors,
		...extra
	});
}

function answersOf(data: FormData): Answers | null {
	try {
		const value = JSON.parse(String(data.get('answers_json') ?? '{}'));
		return value && typeof value === 'object' && !Array.isArray(value) ? (value as Answers) : null;
	} catch {
		return null;
	}
}

async function save(event: RequestEvent, submit: boolean) {
	const data = await event.request.formData();
	const answers = answersOf(data);
	const submittedBy = String(data.get('submitted_by') ?? '').trim();
	if (answers === null) return fail(400, { formError: m.non_field_error(), submittedBy });
	if (submit && !submittedBy) return fail(400, { fields: { submitted_by: [m.required()] }, submittedBy });
	const res = await call(event, 'save/', {
		json: { token: event.params.token, answers, submit, submitted_by: submittedBy }
	});
	return answer(res, { submittedBy, submitted: submit });
}

export const actions: Actions = {
	draft: (event) => save(event, false),
	submit: (event) => save(event, true),
	upload: async (event) => {
		const data = await event.request.formData();
		const file = data.get('attachment');
		if (!(file instanceof File) || file.size === 0)
			return fail(400, { fields: { attachment: [m.er_choose_file()] } });
		const body = new FormData();
		body.set('token', event.params.token);
		body.set('attachment', file, file.name);
		return answer(await call(event, 'upload/', { body }), { uploaded: file.name });
	},
	removeFile: async (event) => {
		const id = String((await event.request.formData()).get('file') ?? '');
		return answer(await call(event, 'remove-file/', { json: { token: event.params.token, file: id } }));
	}
};
