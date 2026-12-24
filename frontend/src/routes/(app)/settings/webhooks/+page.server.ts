import { error, fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { ApiErrors, Page } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

/** R2-1: webhooks (administrators only). */
export interface Webhook {
	id: string;
	name: string;
	url: string;
	events: string[];
	enabled: boolean;
	verify_tls: boolean;
	secret_set: string;
	created_at: string;
}
export interface Delivery {
	id: string;
	event: string;
	status: 'pending' | 'delivered' | 'failed';
	attempts: number;
	response_status: number | null;
	error: string;
	created_at: string;
	delivered_at: string | null;
}

const ID = /^[0-9a-f-]{36}$/i;

export const load: PageServerLoad = async (event) => {
	if (!holdsAnywhere(event.locals.user!.permissions, 'view_webhook')) error(403, m.error_403_title());
	const [list, choices] = await Promise.all([
		api(event, '/webhooks/?limit=200'),
		api(event, '/webhooks/events/')
	]);
	const body = list.ok ? await readJson<Page<Webhook> | Webhook[]>(list) : null;
	return {
		title: m.wh_title(),
		crumbs: [{ label: m.settings_title(), href: '/settings' }, { label: m.wh_title() }],
		hooks: Array.isArray(body) ? body : (body?.results ?? []),
		events: (choices.ok ? await readJson<{ value: string; label: string }[]>(choices) : null) ?? [],
		loadError: list.ok ? null : m.load_failed()
	};
};

function eventsFrom(data: FormData): string[] {
	return [...data.keys()].filter((k) => k.startsWith('event__')).map((k) => k.slice('event__'.length));
}

export const actions: Actions = {
	create: async (event) => {
		const data = await event.request.formData();
		const values = {
			name: String(data.get('name') ?? '').trim(),
			url: String(data.get('url') ?? '').trim(),
			events: eventsFrom(data),
			verify_tls: data.get('verify_tls') === 'on'
		};
		const errors: Record<string, string[]> = {};
		if (!values.name) errors.name = [m.required()];
		if (!values.url) errors.url = [m.required()];
		if (values.events.length === 0) errors.events = [m.wh_events_required()];
		if (Object.keys(errors).length) return fail(400, { values, errors });
		const res = await api(event, '/webhooks/', { method: 'POST', json: { ...values, enabled: true } });
		if (!res.ok) {
			const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
			return fail(400, { values, errors: fieldErrors, error: formErrors.join(' ') || undefined });
		}
		// The signing secret is returned once, to this response only.
		const created = await readJson<{ name: string; secret: string }>(res);
		return { secret: created?.secret ?? '', secretName: created?.name ?? values.name };
	},
	toggle: async (event) => {
		const data = await event.request.formData();
		const id = String(data.get('id') ?? '');
		if (!ID.test(id)) return fail(400, { error: m.non_field_error() });
		const res = await api(event, `/webhooks/${id}/`, {
			method: 'PATCH',
			json: { enabled: data.get('enabled') === 'true' }
		});
		return res.ok ? { saved: true } : fail(res.status, { error: m.error_403_body() });
	},
	ping: async (event) => {
		const id = String((await event.request.formData()).get('id') ?? '');
		if (!ID.test(id)) return fail(400, { error: m.non_field_error() });
		const res = await api(event, `/webhooks/${id}/ping/`, { method: 'POST' });
		if (!res.ok) return fail(res.status, { error: m.error_403_body() });
		const d = await readJson<Delivery>(res);
		return {
			ping: { id, ok: d?.status === 'delivered', status: d?.response_status ?? null, error: d?.error ?? '' }
		};
	},
	delete: async (event) => {
		const id = String((await event.request.formData()).get('id') ?? '');
		if (!ID.test(id)) return fail(400, { deleteError: m.non_field_error() });
		const res = await api(event, `/webhooks/${id}/`, { method: 'DELETE' });
		return res.ok ? { deleted: true } : fail(res.status, { deleteError: m.error_403_body() });
	}
};
