/** AT-FE-HOOKS / AT-FE-PROXY-CSRF — the session hook and the BFF proxy, against a stubbed API. */
import { afterEach, describe, expect, it, vi } from 'vitest';

vi.mock('$app/env/private', () => ({ PUBLIC_BACKEND_API_URL: 'http://api.test/api' }));

const { session } = await import('../src/hooks.server.ts');
const proxy = await import('../src/routes/fe-api/[...path]/+server.ts');
const { load: appLayout } = await import('../src/routes/(app)/+layout.server.ts');

type Cookies = {
	get: (n: string) => string | undefined;
	delete: ReturnType<typeof vi.fn>;
	set: ReturnType<typeof vi.fn>;
};

function cookies(values: Record<string, string>): Cookies {
	return { get: (n) => values[n], delete: vi.fn(), set: vi.fn() };
}

function event(opts: { routeId: string; path?: string; cookies?: Record<string, string> }) {
	const url = new URL(`https://app.test${opts.path ?? '/'}`);
	return {
		url,
		route: { id: opts.routeId },
		cookies: cookies(opts.cookies ?? {}),
		locals: {} as App.Locals,
		request: new Request(url)
	};
}

const USER = {
	id: 'u1',
	email: 'a@b.co',
	first_name: '',
	last_name: '',
	is_admin: false,
	roles: [],
	permissions: {},
	preferences: { theme: 'dark' },
	first_login: false
};

afterEach(() => vi.unstubAllGlobals());

describe('session hook', () => {
	const resolve = vi.fn(
		async (_e: unknown, opts?: { transformPageChunk?: (x: { html: string; done: boolean }) => string }) => {
			const html = opts?.transformPageChunk?.({ html: '<html class="%theme%">', done: true }) ?? '';
			return new Response(html);
		}
	);

	it('sends a visitor without a session to login with a safe next', async () => {
		vi.stubGlobal('fetch', vi.fn());
		const e = event({ routeId: '/(app)/[model]', path: '/perimeters?folder=1' });
		await expect(session({ event: e as never, resolve: resolve as never })).rejects.toMatchObject({
			status: 303,
			location: '/login?next=%2Fperimeters%3Ffolder%3D1'
		});
	});

	it('loads the user from the token and applies the saved theme', async () => {
		const fetchMock = vi.fn(async () => new Response(JSON.stringify(USER), { status: 200 }));
		vi.stubGlobal('fetch', fetchMock);
		const e = event({ routeId: '/(app)/[model]', path: '/perimeters', cookies: { token: 'T' } });
		const res = await session({ event: e as never, resolve: resolve as never });
		expect(e.locals.user?.email).toBe('a@b.co');
		expect(await res.text()).toBe('<html class="dark">');
		const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
		expect(url).toBe('http://api.test/api/iam/current-user/');
		expect(new Headers(init.headers).get('Authorization')).toBe('Token T');
	});

	it('drops an expired token (401) and redirects', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => new Response('', { status: 401 }))
		);
		const e = event({ routeId: '/(app)/analytics', path: '/analytics', cookies: { token: 'old' } });
		await expect(session({ event: e as never, resolve: resolve as never })).rejects.toMatchObject({
			status: 303
		});
		expect(e.cookies.delete).toHaveBeenCalledWith('token', { path: '/' });
	});

	it('keeps the session and answers 503 when the API is down (UAT-UI-08)', async () => {
		for (const fetchMock of [
			vi.fn(async () => {
				throw new TypeError('fetch failed');
			}),
			vi.fn(async () => new Response('', { status: 502 }))
		]) {
			vi.stubGlobal('fetch', fetchMock);
			const e = event({ routeId: '/(app)/analytics', path: '/analytics', cookies: { token: 'T' } });
			const res = await session({ event: e as never, resolve: resolve as never });
			expect(res.status).toBe(200); // no sign-in redirect: the (app) layout answers 503
			expect(e.locals.unreachable).toBe(true);
			expect(e.cookies.delete).not.toHaveBeenCalled();
			await expect(
				appLayout({ locals: e.locals, cookies: e.cookies } as never) as Promise<unknown>
			).rejects.toMatchObject({
				status: 503,
				body: { message: 'The server could not be reached. Try again.' }
			});
		}
	});

	it('leaves public routes alone', async () => {
		vi.stubGlobal('fetch', vi.fn());
		const e = event({ routeId: '/(authentication)/login', path: '/login' });
		const res = await session({ event: e as never, resolve: resolve as never });
		expect(res.status).toBe(200);
		expect(e.locals.user).toBeNull();
	});
});

describe('fe-api proxy', () => {
	function call(method: string, headers: Record<string, string>, path = '/fe-api/perimeters/1/') {
		const url = new URL(`https://app.test${path}`);
		const fetchMock = vi.fn(
			async () =>
				new Response('{"ok":true}', {
					status: 200,
					headers: { 'content-type': 'application/json', 'set-cookie': 'x=1' }
				})
		);
		const handler = (proxy as unknown as Record<string, (e: unknown) => Promise<Response>>)[method]!;
		const run = handler({
			request: new Request(url, {
				method,
				headers,
				body: ['GET', 'HEAD'].includes(method) ? undefined : '{}'
			}),
			url,
			locals: { token: 'T' },
			fetch: fetchMock
		});
		return { run, fetchMock };
	}

	it('rejects a state-changing request from another origin (403)', async () => {
		const { run, fetchMock } = call('PATCH', { origin: 'https://evil.example' });
		await expect(run).rejects.toMatchObject({ status: 403 });
		expect(fetchMock).not.toHaveBeenCalled();
	});

	it('rejects a state-changing request without Origin', async () => {
		const { run } = call('DELETE', {});
		await expect(run).rejects.toMatchObject({ status: 403 });
	});

	it('forwards same-origin writes with the token, and never forwards Set-Cookie', async () => {
		const { run, fetchMock } = call('PATCH', {
			origin: 'https://app.test',
			'content-type': 'application/json'
		});
		const res = await run;
		expect(res.status).toBe(200);
		expect(res.headers.get('set-cookie')).toBeNull();
		const [target, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
		expect(target).toBe('http://api.test/api/perimeters/1/');
		expect(new Headers(init.headers).get('Authorization')).toBe('Token T');
	});

	it('lets reads through and keeps the query string', async () => {
		const { run, fetchMock } = call('GET', {}, '/fe-api/perimeters/?search=x');
		await run;
		expect((fetchMock.mock.calls as unknown as [string][])[0]?.[0]).toBe(
			'http://api.test/api/perimeters/?search=x'
		);
	});

	it.each(['/fe-api/%2e%2e/admin/', '/fe-api/a%5Cb/', '/fe-api/a/%2F%2Fevil/'])(
		'refuses %s',
		async (path) => {
			const { run, fetchMock } = call('GET', {}, path);
			await expect(run).rejects.toMatchObject({ status: 400 });
			expect(fetchMock).not.toHaveBeenCalled();
		}
	);
});
