/** The (app) layout's domain choice (Spec §11.1, D-18): the switcher's ?folder= first, then the cookie. */
import { describe, expect, it, vi } from 'vitest';

vi.mock('$app/env/private', () => ({ PUBLIC_BACKEND_API_URL: 'http://api.test/api' }));

const { load } = await import('../src/routes/(app)/+layout.server.ts');

const CORP = '11111111-1111-4111-8111-111111111111';
const CLOUD = '22222222-2222-4222-8222-222222222222';

function event(path: string, cookie: Record<string, string> = {}) {
	const fetch = vi.fn(async (url: string) => {
		if (url.includes('/folders/'))
			return Response.json({
				count: 2,
				results: [
					{ id: CORP, name: 'Corp IT' },
					{ id: CLOUD, name: 'Cloud' }
				]
			});
		return Response.json({ value: {} });
	});
	return {
		url: new URL(`https://app.test${path}`),
		cookies: { get: (n: string) => cookie[n] },
		locals: { token: 'T', unreachable: false, user: { permissions: { view_folder: [CORP, CLOUD] } } },
		fetch
	};
}

describe('(app) layout domain', () => {
	it('takes the domain just chosen over the remembered one', async () => {
		const data = (await load(event(`/analytics?folder=${CLOUD}`, { folder: CORP }) as never)) as {
			folder: string;
		};
		expect(data.folder).toBe(CLOUD);
	});

	it('falls back to the cookie, and ignores a domain the user cannot see', async () => {
		expect(((await load(event('/analytics', { folder: CORP }) as never)) as { folder: string }).folder).toBe(
			CORP
		);
		const unknown = '33333333-3333-4333-8333-333333333333';
		expect(((await load(event(`/analytics?folder=${unknown}`) as never)) as { folder: string }).folder).toBe(
			''
		);
	});
});

describe('(app) layout menu', () => {
	it('restores the menu as the user left it', async () => {
		type Nav = { nav: { mini: boolean; groups: Record<string, boolean> } };
		const left = (await load(
			event('/analytics', { nav_mini: '1', nav_open: 'library:1,administration:0' }) as never
		)) as Nav;
		expect(left.nav).toEqual({ mini: true, groups: { library: true, administration: false } });
		expect(((await load(event('/analytics') as never)) as Nav).nav).toEqual({ mini: false, groups: {} });
	});
});
