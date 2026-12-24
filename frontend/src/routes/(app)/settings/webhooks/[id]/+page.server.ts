import { error } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson } from '#lib/server/backend.ts';
import type { Delivery, Webhook } from '../+page.server.ts';
import type { PageServerLoad } from './$types';

/** R2-1: one webhook's last 50 deliveries. */
export const load: PageServerLoad = async (event) => {
	const id = event.params.id;
	if (!/^[0-9a-f-]{36}$/i.test(id)) error(404, m.error_404_body());
	const [hookRes, delRes] = await Promise.all([
		api(event, `/webhooks/${id}/`),
		api(event, `/webhooks/${id}/deliveries/`)
	]);
	if (hookRes.status === 404) error(404, m.error_404_body());
	if (hookRes.status === 403) error(403, m.error_403_title());
	const hook = hookRes.ok ? await readJson<Webhook>(hookRes) : null;
	return {
		title: hook?.name ?? m.wh_title(),
		crumbs: [
			{ label: m.settings_title(), href: '/settings' },
			{ label: m.wh_title(), href: '/settings/webhooks' },
			{ label: hook?.name ?? '' }
		],
		hook,
		deliveries: (delRes.ok ? await readJson<Delivery[]>(delRes) : null) ?? [],
		loadError: hookRes.ok && delRes.ok ? null : m.load_failed()
	};
};
