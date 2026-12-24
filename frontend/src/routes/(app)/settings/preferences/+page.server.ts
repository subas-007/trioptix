import { fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, THEME_COOKIE } from '#lib/server/backend.ts';
import type { Actions, PageServerLoad } from './$types';

interface NotificationChoice {
	kind: string;
	label: string;
	in_app: boolean;
	email: boolean;
}

interface NotificationStatus {
	email_configured: boolean;
	email_enabled: boolean;
	choices: NotificationChoice[];
}

const THEMES = ['light', 'dark', 'system'];
const LANGS = ['en', 'fr'];

export const load: PageServerLoad = async (event) => {
	const { locals, cookies } = event;
	// R2-1: whether email copies of notifications reach this user, and whether the server sends mail.
	const res = await api(event, '/notifications/status/');
	const status = res.ok ? await readJson<NotificationStatus>(res) : null;
	return {
		title: m.preferences(),
		crumbs: [{ label: m.settings_title(), href: '/settings' }, { label: m.preferences() }],
		theme: locals.theme,
		lang: cookies.get('PARAGLIDE_LOCALE') ?? locals.user!.preferences.lang ?? 'en',
		emailEnabled: status?.email_enabled ?? true,
		emailConfigured: status?.email_configured ?? false,
		// R3-0: the user's choice per event kind, in-app and email separately.
		choices: status?.choices ?? []
	};
};

export const actions: Actions = {
	default: async (event) => {
		const data = await event.request.formData();
		const theme = String(data.get('theme') ?? '');
		const lang = String(data.get('lang') ?? '');
		if (!THEMES.includes(theme) || !LANGS.includes(lang)) return fail(400, { error: m.non_field_error() });
		// An unticked box is not sent: every kind listed on the page is saved, ticked or not.
		const kinds = data.getAll('kind').map(String);
		const notification_choices = Object.fromEntries(
			kinds.map((kind) => [kind, { in_app: data.has(`in_app:${kind}`), email: data.has(`email:${kind}`) }])
		);
		const res = await api(event, '/iam/current-user/', {
			method: 'PATCH',
			json: {
				preferences: {
					theme,
					lang,
					email_notifications: data.get('email_notifications') === 'on',
					...(kinds.length ? { notification_choices } : {})
				}
			}
		});
		if (!res.ok) return fail(400, { error: m.non_field_error() });
		const year = 60 * 60 * 24 * 365;
		event.cookies.set(THEME_COOKIE, theme, { path: '/', httpOnly: false, sameSite: 'lax', maxAge: year });
		event.cookies.set('PARAGLIDE_LOCALE', lang, {
			path: '/',
			httpOnly: false,
			sameSite: 'lax',
			maxAge: year
		});
		return { saved: true };
	}
};
