import { m } from '#lib/paraglide/messages.js';
import { api, readJson } from '#lib/server/backend.ts';
import { REGISTRY, URL_MODELS } from '#lib/utils/crud.ts';
import type { Page, Ref } from '#lib/types.ts';
import type { PageServerLoad } from './$types';

export interface AuditEntry {
	id: number;
	timestamp: string;
	actor: Ref | null;
	action: string;
	model: string;
	object_id: string;
	object_repr: string;
	changes: Record<string, [unknown, unknown]> | string | null;
}

export const load: PageServerLoad = async (event) => {
	const query = new URLSearchParams({ limit: '50' });
	for (const key of ['offset', 'actor', 'model', 'date_from', 'date_to']) {
		const value = event.url.searchParams.get(key);
		if (value) query.set(key, value);
	}
	// Filter options (UAT-PLT-02): the people who can act, and the kinds of object the interface names.
	const [res, usersRes] = await Promise.all([
		api(event, `/audit-log/?${query}`),
		api(event, '/users/?ordering=email&limit=500')
	]);
	const users = usersRes.ok
		? ((await readJson<Page<{ id: string; email: string }>>(usersRes))?.results ?? [])
		: [];
	// A filtered view (policies: applied controls of one category) logs as its model: listed once.
	const models = URL_MODELS.filter((u) => !REGISTRY[u].fixed)
		.map((u) => ({ value: REGISTRY[u].model, label: REGISTRY[u].plural() }))
		.sort((a, b) => a.label.localeCompare(b.label));
	return {
		actors: users.map((u) => ({ value: u.id, label: u.email })),
		models,
		title: m.audit_log_title(),
		crumbs: [{ label: m.settings_title(), href: '/settings' }, { label: m.audit_log_title() }],
		page: res.ok ? await readJson<Page<AuditEntry>>(res) : null,
		loadError: res.ok ? null : res.status === 403 ? m.error_403_body() : m.load_failed(),
		offset: Number(event.url.searchParams.get('offset') ?? 0) || 0
	};
};
