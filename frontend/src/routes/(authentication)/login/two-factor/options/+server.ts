/** R3-1: security key options for this sign-in, fetched by the page (same origin only). */
import { error, json, type RequestHandler } from '@sveltejs/kit';
import { backend, readJson } from '#lib/server/backend.ts';
import { readChallenge } from '#lib/server/twoFactor.ts';

export const POST: RequestHandler = async ({ cookies, request, url, fetch }) => {
	if (request.headers.get('origin') !== url.origin) error(403, 'Cross-origin request refused.');
	const challenge = readChallenge(cookies, 'verify');
	if (!challenge) error(400, 'This sign-in has expired.');
	const res = await backend(
		null,
		'/iam/login/security-key/options/',
		{ method: 'POST', json: { challenge: challenge.challenge } },
		fetch
	);
	if (!res.ok) error(400, 'No security key for this sign-in.');
	return json(await readJson<{ options: unknown }>(res));
};
