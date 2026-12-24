import { m } from '#lib/paraglide/messages.js';
import { getJson } from '#lib/server/crud.ts';
import type { AssistantStatus } from '#lib/utils/assistant.ts';
import type { PageServerLoad } from './$types';

/** R3-7: the assistant. The conversation lives in the page; each question goes to the API. */
export const load: PageServerLoad = async (event) => {
	const status = await getJson<AssistantStatus>(event, '/assistant/');
	return { status, title: m.as_title() };
};
