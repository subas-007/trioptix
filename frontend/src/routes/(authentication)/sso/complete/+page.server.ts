/** R3-1: after a SAML sign-in, the API sends the browser here with a single-use code. */
import { finishSso } from '#lib/server/sso.ts';
import { m } from '#lib/paraglide/messages.js';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ url, cookies, fetch }) => {
	const code = url.searchParams.get('code');
	if (!code) return { error: m.sso_failed() };
	return finishSso('/iam/sso/exchange/', { code }, { cookies, url, fetch });
};
