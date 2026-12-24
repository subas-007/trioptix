/**
 * R3-5 (docs/14-R3-Plan.md exit gate): a metric built in the app equals its list with the same
 * filters, shows on the dashboard, and the feeds answer a personal access token only.
 */
import { expect, request, test, type Page } from '@playwright/test';
import { adminApi } from './helpers.ts';
import { world } from './world.ts';

async function signInAdmin(page: Page) {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(process.env.E2E_ADMIN_EMAIL ?? '');
	await page.getByLabel('Password').fill(process.env.E2E_ADMIN_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

test('metrics: built from a list and its filters, on the dashboard, and fed with a token', async ({
	page
}) => {
	const w = world();
	const api = await adminApi();
	const marker = `Metric control ${w.run}`;
	for (const [i, status] of ['active', 'active', 'to_do'].entries()) {
		const made = await api.post('/api/applied-controls/', {
			data: { name: `${marker} ${i + 1}`, folder: w.domain.id, status }
		});
		expect(made.status(), await made.text()).toBe(201);
	}

	await signInAdmin(page);
	await page.goto('/metrics/new');
	const form = page.locator('section', { has: page.getByRole('heading', { name: 'Definition' }) });
	const name = `Active controls ${w.run}`;
	await form.getByLabel('Name').fill(name);
	await form.getByLabel('Domain').selectOption({ label: w.domain.name });
	await form.getByLabel('List').selectOption({ label: 'Applied controls' });
	await form.getByRole('button', { name: 'Add filter' }).click();
	await form.getByLabel('Filter 1').selectOption({ label: 'Status' });
	await form.getByRole('checkbox', { name: 'Active', exact: true }).check();
	await form.getByRole('button', { name: 'Add filter' }).click();
	await form.getByLabel('Filter 2').selectOption({ label: 'Search' });
	await form.getByLabel('Values of Search').fill(marker);
	await form.getByLabel('Target').fill('3');
	await page.getByRole('button', { name: 'Create metric' }).click();
	await page.waitForURL(/\/metrics\/[0-9a-f-]{36}/);
	const tile = page.getByTestId('metric-tile');
	await expect(tile).toContainText('2');
	await expect(tile).toContainText('Off target');

	// The same count as the list with the same filters.
	const id = page.url().split('/metrics/')[1]!.split('?')[0]!;
	const metric = (await (await api.get(`/api/metrics/${id}/`)).json()) as { value: number };
	const list = await api.get(`/api/applied-controls/?status=active&search=${encodeURIComponent(marker)}`);
	expect(metric.value).toBe(((await list.json()) as { count: number }).count);

	await page.goto('/analytics');
	await expect(page.getByRole('heading', { name: 'Metrics', exact: true })).toBeVisible();
	await expect(page.getByTestId('metric-tile').filter({ hasText: name })).toBeVisible();

	await page.goto('/settings/tokens');
	await expect(page.getByTestId('power-query')).toContainText('/api/feeds/applied-controls/');

	// Feeds: a personal access token is answered; the session token is not.
	const made = await api.post('/api/iam/auth-tokens/', { data: { name: `Power BI ${w.run}`, days: 1 } });
	expect(made.status(), await made.text()).toBe(201);
	const { token } = (await made.json()) as { token: string };
	const feed = await request.newContext({
		baseURL: process.env.E2E_BASE_URL ?? 'https://localhost:8443',
		ignoreHTTPSErrors: true,
		extraHTTPHeaders: { Authorization: `Token ${token}` }
	});
	const rows = (await (await feed.get('/api/feeds/applied-controls/')).json()) as { name: string }[];
	expect(rows.filter((r) => r.name.startsWith(marker))).toHaveLength(3);
	expect((await api.get('/api/feeds/applied-controls/')).status()).toBe(401);
	await feed.dispose();
	await api.dispose();
});
