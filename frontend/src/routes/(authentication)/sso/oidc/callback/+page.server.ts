/** R3-1: the identity provider sends the browser back here with a code and the state. */
import { finishSso } from '#lib/server/sso.ts';
import { m } from '#lib/paraglide/messages.js';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ url, cookies, fetch }) => {
	const code = url.searchParams.get('code');
	const state = url.searchParams.get('state');
	// The provider may answer with an error instead (the user cancelled, or access was refused).
	if (!code || !state) return { error: url.searchParams.get('error_description') ?? m.sso_failed() };
	return finishSso('/iam/sso/oidc/finish/', { code, state }, { cookies, url, fetch });
};
