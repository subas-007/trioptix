/** R2-6: someone without an account uploads files into the one evidence a request link is for. */
import { error, fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { backend, readJson, splitErrors } from '#lib/server/backend.ts';
import type { ApiErrors } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

export interface RequestPreview {
	evidence: string;
	note: string;
	requested_by: string;
	expires_at: string;
	uploads_left: number;
	max_size_mb: number;
}

async function preview(token: string, fetchFn: typeof fetch): Promise<RequestPreview | null | 'unreachable'> {
	try {
		const res = await backend(
			null,
			'/evidence-request/preview/',
			{ method: 'POST', json: { token } },
			fetchFn
		);
		if (res.status === 404 || res.status === 400) return null;
		if (!res.ok) return 'unreachable';
		return await readJson<RequestPreview>(res);
	} catch {
		return 'unreachable';
	}
}

export const load: PageServerLoad = async ({ params, fetch }) => {
	const request = await preview(params.token, fetch);
	if (request === 'unreachable') error(503, m.server_unreachable());
	return { request, title: m.er_public_title() };
};

export const actions: Actions = {
	default: async ({ request, params, fetch }) => {
		const data = await request.formData();
		const file = data.get('attachment');
		const submittedBy = String(data.get('submitted_by') ?? '').trim();
		const fields: Record<string, string[]> = {};
		if (!(file instanceof File) || file.size === 0) fields.attachment = [m.er_choose_file()];
		if (!submittedBy) fields.submitted_by = [m.required()];
		if (Object.keys(fields).length) return fail(400, { fields, submittedBy });
		const body = new FormData();
		body.set('token', params.token);
		body.set('attachment', file as File, (file as File).name);
		body.set('submitted_by', submittedBy);
		body.set('observation', String(data.get('observation') ?? ''));
		let res: Response;
		try {
			res = await backend(null, '/evidence-request/upload/', { method: 'POST', body }, fetch);
		} catch {
			return fail(502, { formError: m.server_unreachable(), submittedBy });
		}
		if (res.ok) {
			const left = (await readJson<RequestPreview>(res))?.uploads_left ?? 0;
			return { sent: (file as File).name, left, submittedBy };
		}
		const parsed = splitErrors(await readJson<ApiErrors>(res));
		const formError = [...(parsed.fieldErrors.token ?? []), ...parsed.formErrors].join(' ');
		return fail(res.status === 429 ? 429 : 400, {
			fields: { attachment: parsed.fieldErrors.attachment ?? [] },
			formError: formError || (parsed.fieldErrors.attachment ? '' : m.non_field_error()),
			submittedBy
		});
	}
};
