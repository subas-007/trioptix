/** R3-2: an evidence file through an audit share; the token stays in the request body upstream. */
import { error, type RequestHandler } from '@sveltejs/kit';
import { backend } from '#lib/server/backend.ts';

const PASS = [
	'content-type',
	'content-disposition',
	'content-length',
	'x-content-type-options',
	'content-security-policy'
];

export const POST: RequestHandler = async ({ params, request, url, fetch }) => {
	if (request.headers.get('origin') !== url.origin) error(403, 'Cross-origin request refused.');
	const file = String((await request.formData()).get('file') ?? '');
	if (!/^[0-9a-f-]{36}$/i.test(file)) error(400, 'Invalid file.');
	const res = await backend(
		null,
		'/audit-share/file/',
		{ method: 'POST', json: { token: params.token, file } },
		fetch
	);
	if (!res.ok) error(res.status === 429 ? 429 : 404, 'This file is not available.');
	const headers = new Headers();
	for (const name of PASS) {
		const value = res.headers.get(name);
		if (value) headers.set(name, value);
	}
	return new Response(res.body, { status: 200, headers });
};
