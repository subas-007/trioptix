import { error } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { getJson } from '#lib/server/crud.ts';
import type { Page } from '#lib/types.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { Metric } from '#lib/utils/metrics.ts';
import type { PageServerLoad } from './$types';

/** R3-5: every metric the user may see, as tiles. */
export const load: PageServerLoad = async (event) => {
	if (!holdsAnywhere(event.locals.user!.permissions, 'view_metric')) error(403, m.error_403_title());
	const page = await getJson<Page<Metric>>(event, '/metrics/?limit=200&ordering=name');
	return {
		metrics: page.results,
		canAdd: holdsAnywhere(event.locals.user!.permissions, 'add_metric'),
		title: m.nav_metrics(),
		crumbs: [{ label: m.nav_metrics() }]
	};
};
