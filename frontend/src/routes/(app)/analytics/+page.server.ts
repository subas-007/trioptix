import { m } from '#lib/paraglide/messages.js';
import { api, readJson } from '#lib/server/backend.ts';
import type { MatrixDefinition } from '#lib/components/RiskMatrixGrid.svelte';
import type { RiskLevel } from '#lib/utils/risk.ts';
import type { Choice, Page, Ref } from '#lib/types.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { Metric } from '#lib/utils/metrics.ts';
import { parseRange, type Executive } from '#lib/utils/executive.ts';
import { redirect } from '@sveltejs/kit';
import { isAuditeeOnly } from '#lib/utils/navData.ts';
import type { PageServerLoad } from './$types';

type Item = { id: string; ref_id: string; name: string };

export interface Overview {
	today: string;
	folder: Ref | null;
	audits: {
		count: number;
		by_status: Record<string, number>;
		avg_progress: number | null;
		top: (Item & { status: string; progress: number; compliance_percentage: number | null })[];
	};
	requirements: { by_result: Record<string, number> };
	controls: {
		by_status: Record<string, number>;
		overdue: { count: number; items: (Item & { status: string; eta: string | null })[] };
		upcoming: { count: number; items: (Item & { status: string; eta: string | null })[] };
	};
	risks: {
		count: number;
		by_current_level: {
			risk_matrix: Ref;
			definition: MatrixDefinition;
			levels: (RiskLevel & { count: number })[];
			unrated: number;
			cells: { probability: number; impact: number; count: number }[];
		}[];
		high: { count: number; items: (Item & { risk_assessment: Ref; current_level: RiskLevel | null })[] };
		by_treatment: Record<string, number>;
	};
	evidences: { expired: number; expiring_30d: number };
	assignments: { mine: { count: number; by_status: Record<string, number> } };
}

const CHOICES = {
	results: 'requirement-assessments/result',
	auditStatus: 'compliance-assessments/status',
	controlStatus: 'applied-controls/status',
	treatment: 'risk-scenarios/treatment'
} as const;

/** The dashboard (Spec §11.3 item 1, FR-RPT-01): the overview of what the user may see, in the chosen domain. */
export const load: PageServerLoad = async (event) => {
	// An auditee's work is its assignments (Spec §11.1): the organisation's dashboard is not theirs.
	if (isAuditeeOnly(event.locals.user!)) redirect(303, '/my-assignments');
	const { folder } = await event.parent();
	const query = folder ? `?folder=${folder}` : '';
	const range = parseRange(event.url.searchParams.get('range'));
	const execQuery = new URLSearchParams({ days: String(range), ...(folder ? { folder } : {}) });
	// R3-5: the metrics chosen for the dashboard, for whoever may see metrics.
	const seesMetrics = holdsAnywhere(event.locals.user!.permissions, 'view_metric');
	const [res, exec, metricsRes, ...lists] = await Promise.all([
		api(event, `/analytics/overview/${query}`),
		api(event, `/analytics/executive/?${execQuery}`),
		seesMetrics ? api(event, '/metrics/?on_dashboard=true&limit=12&ordering=name') : null,
		...Object.values(CHOICES).map(async (path) => {
			const r = await api(event, `/${path}/`);
			return r.ok ? ((await readJson<Choice[]>(r)) ?? []) : [];
		})
	]);
	const choices = Object.fromEntries(Object.keys(CHOICES).map((k, i) => [k, lists[i] ?? []])) as Record<
		keyof typeof CHOICES,
		Choice[]
	>;
	return {
		title: m.nav_dashboard(),
		welcome: event.url.searchParams.has('welcome'),
		overview: res.ok ? await readJson<Overview>(res) : null,
		executive: exec.ok ? await readJson<Executive>(exec) : null,
		metrics: metricsRes?.ok ? ((await readJson<Page<Metric>>(metricsRes))?.results ?? []) : [],
		// A section that failed says so where it would stand, so a missing part is never read as "none".
		execFailed: !exec.ok,
		metricsFailed: Boolean(metricsRes && !metricsRes.ok),
		range,
		choices
	};
};
