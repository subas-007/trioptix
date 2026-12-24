import { fail, redirect } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson } from '#lib/server/backend.ts';
import type { Page } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

/** R2-1: your notifications, newest first. */
export interface Note {
	id: string;
	kind: string;
	title: string;
	body: string;
	link: string;
	read_at: string | null;
	created_at: string;
}

const ID = /^[0-9a-f-]{36}$/i;

export const load: PageServerLoad = async (event) => {
	const unread = event.url.searchParams.get('unread') === 'true';
	const res = await api(event, `/notifications/?limit=100${unread ? '&unread=true' : ''}`);
	const body = res.ok ? await readJson<Page<Note> | Note[]>(res) : null;
	return {
		title: m.nt_title(),
		unread,
		notes: Array.isArray(body) ? body : (body?.results ?? []),
		loadError: res.ok ? null : m.load_failed()
	};
};

export const actions: Actions = {
	/** Mark it read, then go where it points (a path inside the app only). */
	open: async (event) => {
		const data = await event.request.formData();
		const id = String(data.get('id') ?? '');
		if (!ID.test(id)) return fail(400, { error: m.non_field_error() });
		const res = await api(event, `/notifications/${id}/read/`, { method: 'POST' });
		if (!res.ok) return fail(res.status, { error: m.non_field_error() });
		const note = await readJson<Note>(res);
		const link = note?.link ?? '';
		redirect(303, link.startsWith('/') && !link.startsWith('//') ? link : '/notifications');
	},
	read: async (event) => {
		const id = String((await event.request.formData()).get('id') ?? '');
		if (!ID.test(id)) return fail(400, { error: m.non_field_error() });
		const res = await api(event, `/notifications/${id}/read/`, { method: 'POST' });
		return res.ok ? { read: true } : fail(res.status, { error: m.non_field_error() });
	},
	readAll: async (event) => {
		const res = await api(event, '/notifications/read-all/', { method: 'POST' });
		return res.ok ? { readAll: true } : fail(res.status, { error: m.non_field_error() });
	}
};
