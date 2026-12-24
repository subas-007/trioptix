import { m } from '#lib/paraglide/messages.js';
import { api, readJson } from '#lib/server/backend.ts';
import type { Choice, Ref } from '#lib/types.ts';
import type { PageServerLoad } from './$types';

export interface ThirdPartyOverview {
	kpis: { total_vendors: number; overdue_reviews: number; high_risk_vendors: number; open_findings: number };
	tiers: { tier: string; count: number }[];
	findings_by_severity: { severity: number; count: number }[];
	alerts: {
		kind: 'review_overdue' | 'contract_expired' | 'finding_overdue' | 'renewal' | 'review_due';
		vendor: Ref;
		object: Ref | null;
		date: string | null;
		days: number | null;
	}[];
}

/** Third-party governance overview (release 2, request 6): KPIs, the tier mix, and what is due. */
export const load: PageServerLoad = async (event) => {
	const { folder } = await event.parent();
	const query = folder ? `?folder=${folder}` : '';
	const [res, tiers, severities] = await Promise.all([
		api(event, `/third-party/overview/${query}`),
		api(event, '/vendors/criticality/'),
		api(event, '/vendor-findings/severity/')
	]);
	return {
		overview: res.ok ? await readJson<ThirdPartyOverview>(res) : null,
		tierChoices: tiers.ok ? ((await readJson<Choice[]>(tiers)) ?? []) : [],
		severityChoices: severities.ok ? ((await readJson<Choice[]>(severities)) ?? []) : [],
		title: m.nav_third_party_overview(),
		crumbs: [{ label: m.nav_third_party_overview() }]
	};
};
