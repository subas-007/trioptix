/**
 * UAT dry run (docs/10, WBS 4.1–4.2): helpers shared by the specs.
 *
 * Each test is one UAT case, titled with its id. A case is driven the way docs/10 tells a tester
 * to run it: in the browser when the expected result is something a person sees, and with the
 * same API calls a tester makes from `curl` or the dev-tools console when it is a status code.
 * `method()` records which, and the log generator (uat/report.ts) prints it beside the result.
 */
import { execSync } from 'node:child_process';
import { expect, request, test, type APIRequestContext, type APIResponse, type Page } from '@playwright/test';

export const BASE = process.env.E2E_BASE_URL ?? 'https://localhost:8443';
/** The demo accounts' password (DEMO_PASSWORD in the stack's .env). */
export const DEMO_PW = process.env.UAT_DEMO_PASSWORD ?? '';
/** The administrator the FRESH cases create through the first-run page. */
export const ADMIN = { email: 'uat-admin@uat.test', password: 'Uat-Admin-Pass-2026!' };
/** The compose command for the stack under test (shell-level cases: restart, env changes). */
export const COMPOSE = process.env.UAT_COMPOSE ?? 'docker compose -p triotest';
export const PASSWORD = 'Uat-User-Pass-2026!';

export const demo = {
	admin: 'admin@demo.local',
	manager: 'manager@demo.local',
	analyst: 'analyst@demo.local',
	auditee: 'auditee@demo.local',
	reader: 'reader@demo.local'
} as const;
export const CORP = 'Demo – Corp IT';
export const CLOUD = 'Demo – Cloud Platform';

/** How a case was checked: UI, API, shell, their mixes, or "manual" (needs a person; the test is skipped). */
export function method(how: string, note?: string): void {
	test.info().annotations.push({ type: 'method', description: how + (note ? ` — ${note}` : '') });
}

/** Free-text evidence for the log: what was observed. */
export function evidence(text: string): void {
	test.info().annotations.push({ type: 'evidence', description: text });
}

/** Run a shell command against the stack (compose restart, env changes). Commands are fixed strings in the specs, never outside input. */
export function sh(cmd: string): string {
	return execSync(cmd, { encoding: 'utf-8', stdio: ['ignore', 'pipe', 'pipe'], timeout: 300_000 });
}

/** Log in through the API and return a context that sends the session token (a tester's curl). */
const tokens = new Map<string, string>();
export async function apiAs(email: string, password = passwordOf(email)): Promise<APIRequestContext> {
	let token = tokens.get(email);
	if (!token) {
		const anon = await request.newContext({ baseURL: BASE, ignoreHTTPSErrors: true });
		const res = await anon.post('/api/iam/login/', { data: { email, password } });
		if (!res.ok()) throw new Error(`login ${email}: ${res.status()} ${await res.text()}`);
		token = ((await res.json()) as { token: string }).token;
		await anon.dispose();
		tokens.set(email, token);
	}
	return request.newContext({
		baseURL: BASE,
		ignoreHTTPSErrors: true,
		extraHTTPHeaders: { Authorization: `Token ${token}` }
	});
}

/** An unauthenticated context. */
export function anon(): Promise<APIRequestContext> {
	return request.newContext({ baseURL: BASE, ignoreHTTPSErrors: true });
}

export function passwordOf(email: string): string {
	if (email === ADMIN.email) return ADMIN.password;
	if ((Object.values(demo) as string[]).includes(email)) return DEMO_PW;
	return PASSWORD;
}

/** Forget a cached session token (after logout, password change, deactivation). */
export function forget(email: string): void {
	tokens.delete(email);
}

export async function ok<T = Record<string, unknown>>(res: APIResponse, what = res.url()): Promise<T> {
	if (!res.ok()) throw new Error(`${what}: ${res.status()} ${await res.text()}`);
	return (await res.json()) as T;
}

type Row = { id: string; name?: string; str?: string; ref_id?: string; [k: string]: unknown };

/** Every row of a list the caller may see (up to 500). */
export async function list(api: APIRequestContext, path: string): Promise<Row[]> {
	const sep = path.includes('?') ? '&' : '?';
	const body = await ok<{ results: Row[] }>(await api.get(`${path}${sep}limit=500`), path);
	return body.results;
}

/** The one row whose `name` (or `ref_id`) is `name`. */
export async function byName(api: APIRequestContext, path: string, name: string): Promise<Row> {
	const sep = path.includes('?') ? '&' : '?';
	const rows = await list(api, `${path}${sep}search=${encodeURIComponent(name)}`);
	const row = rows.find((r) => r.name === name || r.ref_id === name);
	if (!row) throw new Error(`${path}: no "${name}" among ${rows.map((r) => r.name ?? r.ref_id).join(', ')}`);
	return row;
}

/** Sign in through the login page. */
export async function login(page: Page, email: string, password = passwordOf(email)): Promise<void> {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(email);
	await page.getByLabel('Password').fill(password);
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

/** A same-origin call through the web app's proxy, with the page's session (the dev-tools console). */
export async function feApi(
	page: Page,
	path: string,
	init: { method?: string; data?: unknown; origin?: string } = {}
): Promise<APIResponse> {
	return page.request.fetch(`/fe-api${path}`, {
		method: init.method ?? 'GET',
		data: init.data,
		headers: { Origin: init.origin ?? BASE }
	});
}

/** A day `days` from today, as `YYYY-MM-DD`. */
export function day(days: number): string {
	const d = new Date();
	d.setDate(d.getDate() + days);
	return d.toISOString().slice(0, 10);
}

/** A short unique suffix for names this run creates. */
export const RUN = Date.now().toString(36).slice(-5);

export { expect, request, test };
