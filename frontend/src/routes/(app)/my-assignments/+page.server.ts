import { m } from '#lib/paraglide/messages.js';
import { transitionAction } from '#lib/server/assignments.ts';
import { api, readJson } from '#lib/server/backend.ts';
import type { Assignment } from '#lib/utils/assignments.ts';
import type { Choice } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

/** My assignments (Spec §11.3 item 5, FR-ASG-10): what the caller was asked to answer. */
export const load: PageServerLoad = async (event) => {
	const [mineRes, statusRes] = await Promise.all([
		api(event, '/requirement-assignments/mine/'),
		api(event, '/requirement-assignments/status/')
	]);
	return {
		assignments: mineRes.ok ? await readJson<Assignment[]>(mineRes) : null,
		statuses: statusRes.ok ? ((await readJson<Choice[]>(statusRes)) ?? []) : [],
		title: m.nav_my_assignments(),
		crumbs: [{ label: m.nav_my_assignments() }]
	};
};

export const actions: Actions = {
	transition: (event) => transitionAction(event)
};
