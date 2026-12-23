/** Builds a fresh domain, perimeter and users through the API (an administrator's token). */
import { writeFileSync } from 'node:fs';
import { request, type APIRequestContext } from '@playwright/test';
import { PASSWORD, STATE_FILE, type World } from './world.ts';

const DEMO_URN = 'urn:demo:risk:library:demo-security-baseline';

async function json<T>(res: Awaited<ReturnType<APIRequestContext['get']>>, what: string): Promise<T> {
	if (!res.ok()) throw new Error(`${what}: ${res.status()} ${await res.text()}`);
	return (await res.json()) as T;
}

export default async function globalSetup(): Promise<void> {
	const baseURL = process.env.E2E_BASE_URL ?? 'https://localhost:8443';
	const email = process.env.E2E_ADMIN_EMAIL;
	const password = process.env.E2E_ADMIN_PASSWORD;
	if (!email || !password) throw new Error('Set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD.');
	const anon = await request.newContext({ baseURL, ignoreHTTPSErrors: true });
	const { token } = await json<{ token: string }>(
		await anon.post('/api/iam/login/', { data: { email, password } }),
		'login'
	);
	const api = await request.newContext({
		baseURL,
		ignoreHTTPSErrors: true,
		extraHTTPHeaders: { Authorization: `Token ${token}` }
	});
	const run = Date.now().toString(36);

	// The demo framework, loaded once per stack.
	const stored = await json<{ results: { id: string; urn: string }[] }>(
		await api.get(`/api/stored-libraries/?limit=200`),
		'stored libraries'
	);
	const demo = stored.results.find((s) => s.urn === DEMO_URN);
	if (!demo) throw new Error('The demo library is not stored.');
	await api.post(`/api/stored-libraries/${demo.id}/import/`); // 400 when already loaded
	const frameworks = await json<{ results: { id: string; name: string }[] }>(
		await api.get('/api/frameworks/?limit=200'),
		'frameworks'
	);
	const framework = frameworks.results[0];
	if (!framework) throw new Error('No framework.');

	const domain = await json<{ id: string; name: string }>(
		await api.post('/api/folders/', { data: { name: `E2E ${run}` } }),
		'domain'
	);
	const perimeter = await json<{ id: string; name: string }>(
		await api.post('/api/perimeters/', { data: { name: `Office ${run}`, folder: domain.id } }),
		'perimeter'
	);
	const groups = await json<{ results: { id: string; name: string }[] }>(
		await api.get(`/api/user-groups/?folder=${domain.id}&limit=50`),
		'groups'
	);
	const group = (role: string) => {
		const found = groups.results.find((g) => g.name.endsWith(`- ${role}`));
		if (!found) throw new Error(`No ${role} group.`);
		return found.id;
	};
	const users: World['users'] = { manager: '', auditee: '', analyst: '', reader: '' };
	for (const [key, role] of [
		['manager', 'Domain manager'],
		['auditee', 'Auditee'],
		['analyst', 'Analyst'],
		['reader', 'Reader']
	] as const) {
		const address = `${key}-${run}@e2e.test`;
		const user = await json<{ id: string }>(
			await api.post('/api/users/', { data: { email: address, password: PASSWORD, first_name: key } }),
			`user ${key}`
		);
		await json(
			await api.post(`/api/user-groups/${group(role)}/members/`, { data: { add: [user.id], remove: [] } }),
			`members ${key}`
		);
		users[key] = address;
	}
	// E2E-4 rates on the demo library's matrix; E2E-5 tries to change a control it may only read.
	const matrices = await json<{ results: { id: string; name: string }[] }>(
		await api.get('/api/risk-matrices/?limit=200'),
		'risk matrices'
	);
	const matrix = matrices.results[0];
	if (!matrix) throw new Error('No risk matrix.');
	const control = await json<{ id: string; name: string }>(
		await api.post('/api/applied-controls/', {
			data: { name: `Read-only control ${run}`, folder: domain.id }
		}),
		'control'
	);
	const state: World = { run, domain, perimeter, framework, matrix, control, users };
	writeFileSync(STATE_FILE, JSON.stringify(state, null, 2));
	await api.dispose();
	await anon.dispose();
}
