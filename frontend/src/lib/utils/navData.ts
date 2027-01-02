/**
 * Sidebar (docs/12, OQ-20 order; regrouped in the UI review of 2026-12-23). Daily work first;
 * Library and Administration fold away. Personal settings live in the account menu; everything an
 * administrator configures is under Administration, in three sections. Visibility is LG-23.
 */
import { m } from '#lib/paraglide/messages.js';
import type { CurrentUser } from '#lib/types.ts';
import { holdsAnywhere } from './crud.ts';

export interface NavItem {
	href: string;
	label: () => string;
	/** LG-23: shown only with `view_<model>` somewhere. Absent = everyone but auditees. */
	model?: string;
	/** Shown to auditees too (footer items). */
	everyone?: boolean;
	/** A second right the item needs: every role may view the user directory (for pickers, ADR-0008),
	 * but only people who can see groups get the user administration (UAT-UI-01). */
	also?: string;
	/** The module's feature flag (FR-PLT-04): hidden while it is off. */
	flag?: string;
	/** Administrators only (the pages that check `is_admin`, not a permission). */
	admin?: boolean;
	/** The sub-heading the item falls under in a long group; shown above the first visible item of it. */
	section?: () => string;
	children?: NavItem[];
}

/** Who the menu is for: the roles and rights, and whether the person is an administrator. */
export type NavUser = Pick<CurrentUser, 'roles' | 'permissions'> & { is_admin?: boolean };

export interface NavGroup {
	id: string;
	label: () => string;
	items: NavItem[];
	/** Rarely used groups fold away; closed unless the user opened them or the current page is in them. */
	collapsible?: boolean;
}

const ORG = () => m.nav_section_organisation();
const ACCESS = () => m.nav_section_access();
const SYSTEM = () => m.nav_section_system();

export const NAV: NavGroup[] = [
	{
		id: 'overview',
		label: () => m.nav_group_overview(),
		items: [
			{ href: '/analytics', label: () => m.nav_dashboard() },
			{ href: '/metrics', label: () => m.nav_metrics(), model: 'metric' },
			{ href: '/calendar', label: () => m.nav_calendar() },
			{ href: '/xray', label: () => m.nav_xray() },
			{ href: '/assistant', label: () => m.nav_assistant() },
			// FR-ASG-10: everyone may be an assignee; auditees see only this (Spec §11.1).
			{ href: '/my-assignments', label: () => m.nav_my_assignments(), everyone: true, flag: 'compliance' }
		]
	},
	{
		id: 'compliance',
		label: () => m.nav_group_compliance(),
		items: [
			{
				href: '/compliance-assessments',
				label: () => m.model_complianceassessment_plural(),
				model: 'complianceassessment',
				flag: 'compliance'
			},
			{ href: '/campaigns', label: () => m.model_campaign_plural(), model: 'campaign', flag: 'compliance' },
			{
				href: '/requirement-assignments',
				label: () => m.nav_all_assignments(),
				model: 'requirementassignment',
				flag: 'compliance'
			},
			{ href: '/evidences', label: () => m.model_evidence_plural(), model: 'evidence', flag: 'evidence' }
		]
	},
	{
		id: 'risk',
		label: () => m.nav_group_risk(),
		items: [
			{
				href: '/risk-assessments',
				label: () => m.model_riskassessment_plural(),
				model: 'riskassessment',
				flag: 'risk'
			},
			{
				href: '/risk-scenarios',
				label: () => m.model_riskscenario_plural(),
				model: 'riskscenario',
				flag: 'risk'
			},
			{
				href: '/business-impact-analyses',
				label: () => m.model_businessimpactanalysis_plural(),
				model: 'businessimpactanalysis',
				flag: 'risk'
			},
			{
				href: '/ebios-studies',
				label: () => m.model_ebiosstudy_plural(),
				model: 'ebiosstudy',
				flag: 'risk'
			},
			{
				href: '/risk-acceptances',
				label: () => m.model_riskacceptance_plural(),
				model: 'riskacceptance',
				flag: 'risk'
			},
			{
				href: '/security-exceptions',
				label: () => m.model_securityexception_plural(),
				model: 'securityexception',
				flag: 'risk'
			},
			{
				href: '/findings-assessments',
				label: () => m.model_findingsassessment_plural(),
				model: 'findingsassessment',
				flag: 'risk'
			},
			{ href: '/findings', label: () => m.model_finding_plural(), model: 'finding', flag: 'risk' }
		]
	},
	{
		// Release 2 (request 4): the registers the integration hub feeds.
		id: 'security',
		label: () => m.nav_group_security(),
		items: [
			{
				href: '/vulnerabilities',
				label: () => m.model_vulnerability_plural(),
				model: 'vulnerability',
				flag: 'vulnerabilities'
			},
			{ href: '/patches', label: () => m.model_patch_plural(), model: 'patch', flag: 'patches' },
			{
				href: '/threat-intel',
				label: () => m.model_threatindicator_plural(),
				model: 'threatindicator',
				flag: 'threat_intel'
			},
			{ href: '/incidents', label: () => m.model_incident_plural(), model: 'incident', flag: 'incidents' }
		]
	},
	{
		// Release 2 (request 6): third-party governance.
		id: 'third-party',
		label: () => m.nav_group_third_party(),
		items: [
			{
				href: '/third-party',
				label: () => m.nav_third_party_overview(),
				model: 'vendor',
				flag: 'third_party'
			},
			{ href: '/vendors', label: () => m.model_vendor_plural(), model: 'vendor', flag: 'third_party' },
			{
				href: '/vendor-reviews',
				label: () => m.model_vendorreview_plural(),
				model: 'vendorreview',
				flag: 'third_party'
			},
			{
				href: '/vendor-findings',
				label: () => m.model_vendorfinding_plural(),
				model: 'vendorfinding',
				flag: 'third_party'
			},
			// R3-2: quick forms (also sent from vendor reviews).
			{ href: '/questionnaires', label: () => m.model_questionnaire_plural(), model: 'questionnaire' }
		]
	},
	{
		id: 'controls',
		label: () => m.nav_group_controls(),
		items: [
			{
				href: '/applied-controls',
				label: () => m.model_appliedcontrol_plural(),
				model: 'appliedcontrol'
			},
			{ href: '/policies', label: () => m.model_policy_plural(), model: 'appliedcontrol' },
			{ href: '/kanban', label: () => m.nav_kanban(), model: 'appliedcontrol' },
			{ href: '/assets', label: () => m.model_asset_plural(), model: 'asset', flag: 'assets' }
		]
	},
	{
		id: 'library',
		label: () => m.nav_group_library(),
		collapsible: true,
		items: [
			{ href: '/libraries', label: () => m.nav_libraries(), model: 'storedlibrary' },
			{ href: '/frameworks', label: () => m.model_framework_plural(), model: 'framework' },
			{
				href: '/reference-controls',
				label: () => m.model_referencecontrol_plural(),
				model: 'referencecontrol'
			},
			{ href: '/threats', label: () => m.model_threat_plural(), model: 'threat' },
			{ href: '/risk-matrices', label: () => m.model_riskmatrix_plural(), model: 'riskmatrix' },
			{
				href: '/requirement-mapping-sets',
				label: () => m.model_requirementmappingset_plural(),
				model: 'requirementmappingset'
			}
		]
	},
	{
		id: 'administration',
		label: () => m.nav_group_administration(),
		collapsible: true,
		items: [
			{ href: '/folders', label: () => m.nav_domains(), model: 'folder', section: ORG },
			{ href: '/perimeters', label: () => m.nav_perimeters(), model: 'perimeter', section: ORG },
			{
				href: '/filtering-labels',
				label: () => m.nav_filtering_labels(),
				model: 'filteringlabel',
				section: ORG
			},
			{ href: '/users', label: () => m.nav_users(), model: 'user', also: 'view_usergroup', section: ACCESS },
			{ href: '/user-groups', label: () => m.nav_user_groups(), model: 'usergroup', section: ACCESS },
			{ href: '/teams', label: () => m.nav_teams(), model: 'team', section: ACCESS },
			{
				href: '/settings/invitations',
				label: () => m.nav_invitations(),
				model: 'invitation',
				section: ACCESS
			},
			{
				href: '/role-assignments',
				label: () => m.nav_role_assignments(),
				model: 'roleassignment',
				section: ACCESS
			},
			{ href: '/roles', label: () => m.nav_roles(), model: 'role', section: ACCESS },
			{ href: '/settings/sign-in', label: () => m.nav_sign_in(), admin: true, section: SYSTEM },
			{
				href: '/settings/general',
				label: () => m.nav_general_settings(),
				model: 'globalsettings',
				also: 'change_globalsettings',
				section: SYSTEM
			},
			{
				href: '/settings/feature-flags',
				label: () => m.settings_feature_flags(),
				model: 'featureflags',
				also: 'change_featureflags',
				section: SYSTEM
			},
			{
				href: '/form-customizer',
				label: () => m.nav_form_customizer(),
				model: 'formschema',
				also: 'change_formschema',
				section: SYSTEM
			},
			{
				href: '/settings/assistant',
				label: () => m.nav_assistant_settings(),
				model: 'assistantsettings',
				section: SYSTEM
			},
			// Administrators only: connections hold credentials.
			{ href: '/integrations', label: () => m.nav_integrations(), model: 'connection', section: SYSTEM },
			{ href: '/settings/webhooks', label: () => m.wh_title(), model: 'webhook', section: SYSTEM },
			{ href: '/audit-log', label: () => m.nav_audit_log(), model: 'logentry', section: SYSTEM }
		]
	}
];

export const NAV_FOOTER: NavItem[] = [{ href: '/help', label: () => m.nav_help(), everyone: true }];

/** Groups the user opened (true) or closed (false) by hand; a group not in it uses its default. */
export type GroupState = Record<string, boolean>;

/** Is a collapsible group open? As the user left it, else open only while it holds the current page. */
export function groupOpen(group: NavGroup, state: GroupState, pathname: string): boolean {
	if (!group.collapsible) return true;
	return state[group.id] ?? group.items.some((i) => isCurrent(i.href, pathname));
}

/** The `nav_open` cookie: `library:1,administration:0`. */
export function parseGroupState(raw: string | undefined): GroupState {
	const state: GroupState = {};
	for (const part of (raw ?? '').split(',')) {
		const [id, v] = part.split(':');
		if (id && (v === '1' || v === '0')) state[id] = v === '1';
	}
	return state;
}

export function formatGroupState(state: GroupState): string {
	return Object.entries(state)
		.map(([id, v]) => `${id}:${v ? 1 : 0}`)
		.join(',');
}

/** AUDITEE_ONLY(u) = u's roles = {Auditee}. */
export function isAuditeeOnly(user: Pick<CurrentUser, 'roles'>): boolean {
	return user.roles.length === 1 && user.roles[0] === 'Auditee';
}

/** Feature flags as the API returns them; a flag missing here counts as on. */
export type Flags = Record<string, boolean>;

function itemVisible(item: NavItem, user: NavUser, flags: Flags): boolean {
	if (item.flag && flags[item.flag] === false) return false;
	if (item.admin && !user.is_admin) return false;
	if (item.everyone) return true;
	if (isAuditeeOnly(user)) return false;
	if (item.also && !holdsAnywhere(user.permissions, item.also)) return false;
	return item.model ? holdsAnywhere(user.permissions, `view_${item.model}`) : true;
}

/** SHOW(item) per LG-23. A parent shows while any child shows; it then links to its first visible child. */
export function visibleItems(items: NavItem[], user: NavUser, flags: Flags = {}): NavItem[] {
	const out: NavItem[] = [];
	for (const item of items) {
		if (item.children) {
			const children = visibleItems(item.children, user, flags);
			const first = children[0];
			if (first) out.push({ ...item, href: first.href, children });
		} else if (itemVisible(item, user, flags)) {
			out.push(item);
		}
	}
	return out;
}

export function visibleNav(user: NavUser, flags: Flags = {}): NavGroup[] {
	return NAV.map((g) => ({ ...g, items: visibleItems(g.items, user, flags) })).filter(
		(g) => g.items.length > 0
	);
}

export function visibleFooter(user: NavUser): NavItem[] {
	return visibleItems(NAV_FOOTER, user);
}

/** Is `href` the current page (or a page under it)? */
export function isCurrent(href: string, pathname: string): boolean {
	return pathname === href || pathname.startsWith(`${href}/`);
}
