import { redirect } from '@sveltejs/kit';
import { HOME } from '#lib/utils/gates.ts';
import { isAuditeeOnly } from '#lib/utils/navData.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = ({ locals }) => {
	if (!locals.user) redirect(303, '/login');
	// An auditee's work is its assignments (Spec §11.1); everyone else starts on the dashboard.
	redirect(303, isAuditeeOnly(locals.user) ? '/my-assignments' : HOME);
};
