/**
 * R3-3: a business impact analysis rates an asset over time and shows the gap against its RTO;
 * an EBIOS RM study rates its scenarios and its workshop 5 creates the risk assessment.
 */
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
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

async function created(api: APIRequestContext, path: string, data: Record<string, unknown>): Promise<string> {
	const res = await api.post(`/api/${path}/`, { data });
	expect(res.ok(), `${path}: ${await res.text()}`).toBeTruthy();
	return ((await res.json()) as { id: string }).id;
}

test('a business impact analysis shows the tolerable downtime and the gap', async ({ page }) => {
	const w = world();
	const api = await adminApi();
	const asset = await created(api, 'assets', {
		name: `Order desk ${w.run}`,
		folder: w.domain.id,
		type: 'PR',
		disaster_recovery_objectives: { objectives: { rto: { value: 8 * 3600 } } }
	});
	const bia = await created(api, 'business-impact-analyses', {
		name: `BIA ${w.run}`,
		perimeter: w.perimeter.id,
		risk_matrix: w.matrix.id,
		tolerance: 3
	});
	await created(api, 'asset-assessments', { bia, asset });
	await api.dispose();

	await signInAdmin(page);
	await page.goto(`/business-impact-analyses/${bia}`);
	const grid = page.getByRole('table', { name: /impact of an outage/ });
	const name = `Order desk ${w.run}`;
	await grid.getByRole('combobox', { name: `Impact on ${name} after 1 h` }).selectOption('1');
	await grid.getByRole('combobox', { name: `Impact on ${name} after 4 h` }).selectOption('2');
	await grid.getByRole('combobox', { name: `Impact on ${name} after 1 day` }).selectOption('3');
	await grid.getByRole('button', { name: `Save ${name}` }).click();
	await expect(page.getByText('Changes saved.').first()).toBeVisible();
	const row = grid.getByRole('row', { name: new RegExp(name) });
	await expect(row.getByRole('cell', { name: '4 h', exact: true })).toBeVisible();
	await expect(row).toContainText('Gap');
	await expect(page.getByText('Assets: 1 · Gaps: 1')).toBeVisible();
	// The ratings stay after a reload.
	await page.reload();
	await expect(grid.getByRole('combobox', { name: `Impact on ${name} after 1 day` })).toHaveValue('3');

	const download = page.waitForEvent('download');
	await page.getByRole('link', { name: 'Export XLSX' }).click();
	expect((await download).suggestedFilename()).toMatch(/^bia-bia-.*\.xlsx$/);
});

test('an EBIOS RM study creates its risk assessment in workshop 5', async ({ page }) => {
	const w = world();
	const api = await adminApi();
	const study = await created(api, 'ebios-studies', {
		name: `Study ${w.run}`,
		perimeter: w.perimeter.id,
		risk_matrix: w.matrix.id
	});
	const fe = await created(api, 'feared-events', { study, name: `Data leak ${w.run}`, gravity: 2 });
	const roto = await created(api, 'ro-to', {
		study,
		name: 'Sell customer data',
		risk_origin: 'organised_crime',
		feared_events: [fe]
	});
	const ss = await created(api, 'strategic-scenarios', {
		study,
		name: 'Through the help desk',
		ro_to: roto,
		feared_events: [fe]
	});
	await created(api, 'operational-scenarios', {
		study,
		name: `Phished agent ${w.run}`,
		strategic_scenario: ss
	});
	await api.dispose();

	await signInAdmin(page);
	await page.goto(`/ebios-studies/${study}`);
	await expect(page.getByRole('heading', { name: /Workshop 1/ })).toBeVisible();
	await expect(page.getByRole('heading', { name: /Workshop 5/ })).toBeVisible();
	const likelihood = page.getByRole('combobox', { name: `Likelihood: Phished agent ${w.run}` });
	await likelihood.selectOption('3');
	await expect(likelihood).toHaveValue('3');
	await page.reload();
	await expect(page.getByRole('combobox', { name: `Likelihood: Phished agent ${w.run}` })).toHaveValue('3');

	await page.getByRole('button', { name: 'Create the risk assessment' }).click();
	await expect(page.getByText('Risk assessment saved: 1 scenarios created, 0 updated.')).toBeVisible();
	await page
		.getByRole('region', { name: /Workshop 5/ })
		.getByRole('link')
		.click();
	await expect(page).toHaveURL(/\/risk-assessments\//);
	await expect(page.getByRole('link', { name: `Phished agent ${w.run}` })).toBeVisible();
});
