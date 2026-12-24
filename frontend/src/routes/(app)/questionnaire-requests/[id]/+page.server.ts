/** R3-2: one questionnaire sent by link: its answers, files, and what the sender may do next. */
import { error, fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import type { ApiErrors, Ref } from '#lib/types.ts';
import type { Question } from '#lib/components/QuestionAnswers.svelte';
import type { Actions, PageServerLoad, RequestEvent } from './$types';

export interface SentForm {
	id: string;
	questionnaire: Ref | null;
	vendor_review: Ref | null;
	title: string;
	intro: string;
	questions: Question[];
	recipient_name: string;
	recipient_email: string;
	note: string;
	sent_by: Ref | null;
	status: 'sent' | 'draft' | 'submitted' | 'returned';
	link_state: 'open' | 'submitted' | 'expired' | 'revoked';
	expires_at: string;
	answers: Record<string, string | string[]>;
	result: string;
	score: number | null;
	submitted_by: string;
	submitted_at: string | null;
	return_note: string;
	files: { id: string; filename: string; size: number; created_at: string }[];
	created_at: string;
	permissions?: { change?: boolean };
}

const UUID = /^[0-9a-f-]{36}$/i;

export const load: PageServerLoad = async (event) => {
	if (!UUID.test(event.params.id)) error(404, m.error_404_title());
	const res = await api(event, `/questionnaire-requests/${event.params.id}/`);
	if (res.status === 404) error(404, m.error_404_title());
	if (!res.ok) error(res.status >= 500 ? 502 : res.status, m.load_failed());
	const sent = (await readJson<SentForm>(res))!;
	const parent = sent.vendor_review
		? { label: sent.vendor_review.str, href: `/vendor-reviews/${sent.vendor_review.id}` }
		: sent.questionnaire
			? { label: sent.questionnaire.str, href: `/questionnaires/${sent.questionnaire.id}` }
			: { label: m.model_questionnaire_plural(), href: '/questionnaires' };
	return {
		title: sent.recipient_name || sent.recipient_email || sent.title,
		crumbs: [
			{ label: m.model_questionnaire_plural(), href: '/questionnaires' },
			parent,
			{ label: sent.title }
		],
		sent
	};
};

async function post(event: RequestEvent, path: string, json?: unknown) {
	const res = await api(event, path, { method: 'POST', json });
	if (res.ok) return { done: true };
	const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
	return fail(res.status >= 500 ? 502 : 400, {
		actionError: [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body()
	});
}

export const actions: Actions = {
	revoke: (event) => post(event, `/questionnaire-requests/${event.params.id}/revoke/`),
	sendBack: async (event) => {
		const note = String((await event.request.formData()).get('note') ?? '').trim();
		if (!note) return fail(400, { actionError: m.qr_send_back_note_required() });
		return post(event, `/questionnaire-requests/${event.params.id}/send-back/`, { note });
	}
};
