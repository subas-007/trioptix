/** BFF proxy (Spec §4.1, SEQ-02, LG-22): browser → /fe-api/<path> → API with the httpOnly token. */
import { error, type RequestHandler } from '@sveltejs/kit';
import { apiUrl } from '#lib/server/backend.ts';
import { isProxyAllowed, isProxyPathSafe } from '#lib/utils/gates.ts';

const FORWARD_REQUEST = ['content-type', 'accept', 'accept-language', 'content-disposition'];
const DROP_RESPONSE = new Set([
	'set-cookie',
	'connection',
	'keep-alive',
	'transfer-encoding',
	'content-encoding',
	'content-length'
]);

// The API's URLs end in '/', and a redirect would drop a write's body: keep the path as sent.
export const trailingSlash = 'ignore';

const handler: RequestHandler = async ({ request, url, locals, fetch }) => {
	if (!isProxyAllowed(request.method, request.headers.get('origin'), url.origin)) {
		error(403, 'Cross-origin request refused.');
	}
	if (!url.pathname.startsWith('/fe-api/')) error(400, 'Invalid path.');
	const raw = url.pathname.slice('/fe-api'.length);
	const path = raw.endsWith('/') ? raw : `${raw}/`;
	if (!isProxyPathSafe(path)) error(400, 'Invalid path.');

	const headers = new Headers();
	for (const name of FORWARD_REQUEST) {
		const value = request.headers.get(name);
		if (value) headers.set(name, value);
	}
	if (locals.token) headers.set('Authorization', `Token ${locals.token}`);

	// Buffered, not streamed: a streamed body goes out chunked, without Content-Length, and Django
	// then reads it as empty. BODY_SIZE_LIMIT caps what is held in memory.
	const hasBody = !['GET', 'HEAD'].includes(request.method);
	const upstream = await fetch(apiUrl(path) + url.search, {
		method: request.method,
		headers,
		body: hasBody ? await request.arrayBuffer() : undefined,
		redirect: 'manual'
	});

	const out = new Headers();
	upstream.headers.forEach((value, name) => {
		if (!DROP_RESPONSE.has(name.toLowerCase())) out.set(name, value);
	});
	return new Response(upstream.body, { status: upstream.status, headers: out });
};

export const GET = handler;
export const HEAD = handler;
export const OPTIONS = handler;
export const POST = handler;
export const PUT = handler;
export const PATCH = handler;
export const DELETE = handler;
