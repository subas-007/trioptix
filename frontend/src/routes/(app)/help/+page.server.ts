import { m } from '#lib/paraglide/messages.js';
import { api, readJson } from '#lib/server/backend.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
	const res = await api(event, '/build/').catch(() => null);
	const build = res?.ok ? await readJson<{ product: string; version: string; commit: string }>(res) : null;
	return { title: m.nav_help(), build };
};
