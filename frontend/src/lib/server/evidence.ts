import { fail, type RequestEvent } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import type { ApiErrors } from '#lib/types.ts';
import { api, readJson, splitErrors } from './backend.ts';

/** What an upload form shows after a refusal: errors by field, and the rest in a banner. */
export interface UploadErrors {
	fields: Record<string, string[]>;
	form: string[];
}

const FIELDS = ['name', 'attachment', 'link', 'observation'];
// The API checks size and type again (LG-16); this only saves sending a file the API would refuse.
export const MAX_UPLOAD_BYTES = 25 * 1024 * 1024;

/**
 * Forwards an evidence upload as multipart to `path` (`evidence-revisions/` or a requirement's
 * `upload-evidence/`). `extra` adds fields such as the evidence id. Returns `{uploaded: name}`.
 */
export async function uploadAction(event: RequestEvent, path: string, extra: Record<string, string> = {}) {
	const data = await event.request.formData();
	const body = new FormData();
	const errors: UploadErrors = { fields: {}, form: [] };
	const file = data.get('attachment');
	const link = String(data.get('link') ?? '').trim();
	if (data.has('name')) {
		const name = String(data.get('name') ?? '').trim();
		if (!name) errors.fields.name = [m.required()];
		body.set('name', name);
	}
	if (file instanceof File && file.size > 0) {
		if (file.size > MAX_UPLOAD_BYTES) errors.fields.attachment = [m.evidence_too_large()];
		body.set('attachment', file, file.name);
	} else if (!link) {
		errors.form.push(m.evidence_file_or_link());
	}
	if (link) body.set('link', link);
	body.set('observation', String(data.get('observation') ?? ''));
	for (const [key, value] of Object.entries(extra)) body.set(key, value);
	if (Object.keys(errors.fields).length || errors.form.length) return fail(400, { uploadErrors: errors });

	const res = await api(event, path, { method: 'POST', body });
	if (res.ok) {
		// The new evidence (or the revision's evidence), so a page can link it without a reload.
		const saved = await readJson<Record<string, unknown>>(res);
		const id = String(saved?.id ?? '');
		const label = String(saved?.name ?? '');
		return { uploaded: true, id, str: label };
	}
	const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
	for (const [field, messages] of Object.entries(fieldErrors)) {
		if (FIELDS.includes(field)) errors.fields[field] = messages;
		else errors.form.push(...messages);
	}
	errors.form.push(...formErrors);
	if (!errors.form.length && !Object.keys(errors.fields).length) errors.form.push(m.error_403_body());
	return fail(res.status >= 500 ? 502 : res.status, { uploadErrors: errors });
}
