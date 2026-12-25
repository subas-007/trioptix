/** R3-0: calls to the API carry the visitor's address; other calls are left alone. */
import { describe, expect, it, vi } from 'vitest';

vi.mock('$app/env/private', () => ({ PUBLIC_BACKEND_API_URL: 'http://api.test/api' }));

const { handleFetch } = await import('../src/hooks.server.ts');

type Args = Parameters<typeof handleFetch>[0];

function run(url: string, address: string | Error, headers: Record<string, string> = {}) {
	const seen: Request[] = [];
	const fetch = vi.fn(async (req: Request) => {
		seen.push(req);
		return new Response('ok');
	});
	const event = {
		getClientAddress: () => {
			if (address instanceof Error) throw address;
			return address;
		}
	};
	const args = { event, request: new Request(url, { headers }), fetch } as unknown as Args;
	return { result: handleFetch(args), seen };
}

describe('handleFetch', () => {
	it('sets the visitor address on API calls', async () => {
		const { result, seen } = run('http://api.test/api/iam/login/', '203.0.113.7');
		await result;
		expect(seen[0]!.headers.get('x-forwarded-for')).toBe('203.0.113.7');
	});

	it('replaces any address already on the request', async () => {
		const { result, seen } = run('http://api.test/api/iam/login/', '203.0.113.7', {
			'X-Forwarded-For': '10.0.0.1, 198.51.100.2'
		});
		await result;
		expect(seen[0]!.headers.get('x-forwarded-for')).toBe('203.0.113.7');
	});

	it('drops a forged header when the address is unknown', async () => {
		const { result, seen } = run('http://api.test/api/iam/login/', new Error('none'), {
			'X-Forwarded-For': '10.0.0.1'
		});
		await result;
		expect(seen[0]!.headers.has('x-forwarded-for')).toBe(false);
	});

	it('leaves other hosts alone', async () => {
		const { result, seen } = run('http://api.test.evil/api/x', '203.0.113.7');
		await result;
		expect(seen[0]!.headers.has('x-forwarded-for')).toBe(false);
	});
});
