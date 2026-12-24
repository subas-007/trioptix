import { m } from '#lib/paraglide/messages.js';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { PageServerLoad } from './$types';

/** The settings hub: every section the user may open, nothing else (LG-23). */
export const load: PageServerLoad = ({ locals }) => {
	const p = locals.user!.permissions;
	const sections = [
		{
			href: '/settings/preferences',
			title: m.preferences(),
			body: m.settings_preferences_body(),
			show: true
		},
		{ href: '/settings/password', title: m.change_password(), body: m.settings_password_body(), show: true },
		{ href: '/settings/security', title: m.tf_security_title(), body: m.tf_security_body(), show: true },
		{ href: '/settings/tokens', title: m.access_tokens(), body: m.tokens_hint(), show: true },
		{
			href: '/settings/sign-in',
			title: m.si_title(),
			body: m.si_body(),
			show: Boolean(locals.user!.is_admin)
		},
		{
			href: '/settings/general',
			title: m.settings_general(),
			body: m.settings_general_body(),
			show: holdsAnywhere(p, 'view_globalsettings')
		},
		{
			href: '/settings/feature-flags',
			title: m.settings_feature_flags(),
			body: m.settings_flags_body(),
			show: holdsAnywhere(p, 'view_featureflags')
		},
		{
			href: '/filtering-labels',
			title: m.nav_filtering_labels(),
			body: m.settings_labels_body(),
			show: holdsAnywhere(p, 'view_filteringlabel')
		},
		{
			href: '/settings/invitations',
			title: m.inv_title(),
			body: m.settings_invitations_body(),
			show: holdsAnywhere(p, 'view_invitation')
		},
		{
			href: '/settings/assistant',
			title: m.as_settings_title(),
			body: m.as_settings_body(),
			show: holdsAnywhere(p, 'view_assistantsettings')
		},
		{
			href: '/settings/webhooks',
			title: m.wh_title(),
			body: m.settings_webhooks_body(),
			show: holdsAnywhere(p, 'view_webhook')
		},
		{
			href: '/audit-log',
			title: m.nav_audit_log(),
			body: m.settings_audit_body(),
			show: holdsAnywhere(p, 'view_logentry')
		}
	];
	return {
		title: m.settings_title(),
		sections: sections.filter((s) => s.show).map((s) => ({ href: s.href, title: s.title, body: s.body }))
	};
};
