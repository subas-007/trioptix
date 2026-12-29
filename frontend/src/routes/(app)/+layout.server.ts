import { error } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson } from '#lib/server/backend.ts';
import type { Page, Ref } from '#lib/types.ts';
import { parseGroupState } from '#lib/utils/navData.ts';
import type { LayoutServerLoad } from './$types';

/** The shell's data: the signed-in user (hooks guarantee one) and the domains for the switcher. */
export const load: LayoutServerLoad = async (event) => {
	// The hook could not reach the API (UAT-UI-08): the error page says so and offers Retry.
	if (event.locals.unreachable) error(503, m.server_unreachable());
	const user = event.locals.user!;
	let domains: Ref[] = [];
	if ((user.permissions.view_folder?.length ?? 0) > 0) {
		const res = await api(event, '/folders/?content_type__in=DO,EN&ordering=name&limit=500');
		if (res.ok) {
			const page = await readJson<Page<{ id: string; name: string }>>(res);
			domains = (page?.results ?? []).map((f) => ({ id: f.id, str: f.name }));
		}
	}
	// Feature flags (FR-PLT-04): the sidebar hides a module that is switched off. Unreadable = all on.
	const flagsRes = await api(event, '/settings/feature-flags/');
	const flags = flagsRes.ok
		? ((await readJson<{ value: Record<string, boolean> }>(flagsRes))?.value ?? {})
		: {};
	// The domain just chosen (?folder=, set by the switcher) or the remembered one, only while it is
	// still one the user can see. Reading the URL makes the switch rerun this load and the pages
	// that use it (the dashboard), not only after a reload (D-18).
	const saved = event.url.searchParams.get('folder') ?? event.cookies.get('folder') ?? '';
	const folder = domains.some((d) => d.id === saved) ? saved : '';
	// The menu as the user left it: icons only, and which folding groups are open.
	const nav = {
		mini: event.cookies.get('nav_mini') === '1',
		groups: parseGroupState(event.cookies.get('nav_open'))
	};
	return { user, domains, folder, flags, nav };
};
