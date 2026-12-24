/** R3-2: the auditor pre-read: one audit, read-only, for someone without an account. */
import { error } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { backend, readJson } from '#lib/server/backend.ts';
import type { PageServerLoad } from './$types';

export interface PreRead {
	audit: {
		name: string;
		description: string;
		framework: string;
		status: string;
		eta: string | null;
		due_date: string | null;
	};
	shared_by: string;
	note: string;
	expires_at: string;
	include_evidence: boolean;
	metrics: {
		assessable_count: number;
		progress: number;
		results: Record<string, number>;
		compliance_percentage: number | null;
		score: number | null;
	};
	sections: {
		section: string;
		total: number;
		results: Record<string, number>;
		compliance_percentage: number | null;
	}[];
	requirements: {
		ref_id: string;
		name: string;
		section: string;
		result: string;
		score: number | null;
		observation: string;
		answers: string;
		applied_controls: string[];
		evidences: { name: string; file: { id: string; filename: string; size: number } | null }[];
	}[];
}

export const load: PageServerLoad = async ({ params, fetch }) => {
	let res: Response;
	try {
		res = await backend(null, '/audit-share/', { method: 'POST', json: { token: params.token } }, fetch);
	} catch {
		error(503, m.server_unreachable());
	}
	if (res.status >= 500) error(503, m.server_unreachable());
	const share = res.ok ? await readJson<PreRead>(res) : null;
	return { share, token: params.token, title: share?.audit.name ?? m.link_invalid() };
};
