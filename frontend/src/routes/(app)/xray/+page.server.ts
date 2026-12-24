/** R2-7: X-ray quality checks over what the user may view. */
import { m } from '#lib/paraglide/messages.js';
import { api, readJson } from '#lib/server/backend.ts';
import type { PageServerLoad } from './$types';

export interface XRayItem {
	model: string;
	id: string;
	ref_id: string;
	name: string;
	context: string;
}

export interface XRayCheck {
	key:
		| 'requirements_without_evidence'
		| 'controls_without_owner'
		| 'controls_without_eta'
		| 'scenarios_without_treatment';
	count: number;
	items: XRayItem[];
}

export const load: PageServerLoad = async (event) => {
	const res = await api(event, '/xray/');
	return {
		title: m.nav_xray(),
		crumbs: [{ label: m.nav_xray() }],
		checks: res.ok ? ((await readJson<XRayCheck[]>(res)) ?? []) : [],
		loadError: res.ok ? null : m.load_failed()
	};
};
