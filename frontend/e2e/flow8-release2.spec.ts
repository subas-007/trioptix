/**
 * Release 2 (docs/CHANGELOG.md): the API integration hub, as an administrator. The stack's own
 * backend is an internal address, so the dry run must refuse it and say why (the address guard).
 */
import { expect, test, type Page } from '@playwright/test';
import { login, pick, world } from './world.ts';

async function signInAdmin(page: Page) {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(process.env.E2E_ADMIN_EMAIL ?? '');
	await page.getByLabel('Password').fill(process.env.E2E_ADMIN_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

test('API hub: create a connection, dry-run it, map fields and save', async ({ page }) => {
	const w = world();
	await signInAdmin(page);
	const name = `Scanner ${w.run}`;

	await page.goto('/integrations');
	await expect(page.getByRole('heading', { name: 'Vulnerability management' })).toBeVisible();
	await page.getByRole('button', { name: 'Add connection: Vulnerability management' }).click();
	const drawer = page.locator('section[data-drawer]');
	await drawer.getByLabel('Name').fill(name);
	await drawer.getByLabel('Import into domain').selectOption({ label: w.domain.name });
	await drawer.getByLabel('Endpoint URL').fill('http://backend:8000/api/health/');
	await drawer.getByRole('button', { name: 'Create and set up' }).click();
	await page.waitForURL(/\/integrations\/[0-9a-f-]{36}/);
	await expect(page.getByRole('heading', { name: 'Live troubleshooter' })).toBeVisible();

	// A bearer token is typed, stored, and only ever shown masked.
	await page.getByLabel('Type').selectOption({ label: 'Bearer token' });
	await page.getByLabel('Token', { exact: true }).fill('e2e-secret-token-1234');
	await page.getByRole('button', { name: 'Test connection' }).first().click();
	const report = page.getByTestId('troubleshooter-report');
	await expect(report.locator('[data-code="blocked"]')).toContainText('internal address');
	await expect(report.locator('[data-code="server_side"]')).toBeVisible();

	// One mapping row, saved.
	await page.getByRole('button', { name: 'Add field' }).click();
	await page.getByLabel('API key (JSON) 1').fill('status');
	await page.getByLabel('Trioptix field 1').selectOption({ label: 'Name *' });
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText('Connection saved.')).toBeVisible();
	await page.reload();
	await expect(page.getByLabel('Token', { exact: true })).toHaveAttribute('placeholder', /••••1234/);
	await expect(page.getByLabel('API key (JSON) 1')).toHaveValue('status');
	// Saved now, so this dry run is recorded on the connection.
	await page.getByRole('button', { name: 'Test connection' }).first().click();
	await expect(report.locator('[data-code="blocked"]')).toBeVisible();

	// Listed in its category, with the failed dry run.
	await page.goto('/integrations');
	const row = page.getByRole('listitem').filter({ hasText: name });
	await expect(row).toContainText('Failing');
});

test('Third parties: vendor, review workflow and KPIs', async ({ page }) => {
	const w = world();
	await signInAdmin(page);
	const vendor = `Acme Hosting ${w.run}`;

	await page.goto('/vendors');
	await page
		.getByRole('button', { name: /^Add vendor/i })
		.first()
		.click();
	let drawer = page.locator('section[data-drawer]');
	await drawer.getByRole('textbox', { name: 'Name', exact: true }).fill(vendor);
	await pick(drawer, 'Domain', w.domain.name, w.domain.name);
	await drawer.getByLabel('Criticality tier').selectOption({ label: 'Critical' });
	await drawer.getByRole('button', { name: 'Save' }).click();
	await expect(drawer).toBeHidden();
	await expect(page.getByRole('cell', { name: vendor, exact: true })).toBeVisible();

	// A review: approval needs the evidence reviewed.
	await page.goto('/vendor-reviews');
	await page
		.getByRole('button', { name: /^Add vendor review/i })
		.first()
		.click();
	drawer = page.locator('section[data-drawer]');
	await drawer.getByRole('textbox', { name: 'Name', exact: true }).fill(`Review ${w.run}`);
	await pick(drawer, 'Vendor', vendor, vendor);
	await drawer.getByLabel('Status').selectOption({ label: 'Under review' });
	await drawer.getByRole('button', { name: 'Save' }).click();
	await expect(drawer).toBeHidden();
	await page.getByRole('link', { name: `View Review ${w.run}`, exact: true }).click();
	await page.getByRole('link', { name: 'Edit', exact: true }).click();
	await page.getByLabel('Status').selectOption({ label: 'Approved' });
	await page.getByRole('button', { name: 'Save' }).click();
	await expect(page.getByText(/Record the evidence reviewed/)).toBeVisible();
	await page.getByRole('button', { name: 'Add evidence' }).click();
	await page.getByLabel('Evidence 1 type').selectOption({ label: 'SOC 2 report' });
	await page.getByLabel('Evidence 1 reference').fill('SOC 2 Type II 2026');
	await page.getByRole('button', { name: 'Save' }).click();
	await expect(page.getByText('SOC 2 report: SOC 2 Type II 2026')).toBeVisible();

	await page.goto('/third-party');
	await expect(page.getByText('Total vendors')).toBeVisible();
	await expect(page.getByRole('heading', { name: 'Renewals and reviews' })).toBeVisible();
});

test.describe('product tour', () => {
	// A first sign-in: nothing in local storage says the tour was seen (the config presets it).
	test.use({ storageState: { cookies: [], origins: [] } });

	test('starts on the first sign-in, skips, stays done, and restarts on request', async ({ page }) => {
		const w = world();
		await login(page, w.users.reader);
		const tour = page.getByTestId('tour');
		await expect(tour).toBeVisible({ timeout: 10_000 });
		await expect(tour).toContainText('Welcome to Trioptix');
		await tour.getByRole('button', { name: 'Next' }).click();
		await expect(tour).toContainText('Navigation');
		const saved = page.waitForResponse(
			(r) => r.url().includes('/fe-api/iam/current-user/') && r.request().method() === 'PATCH'
		);
		await tour.getByText('Skip tour', { exact: true }).click();
		await expect(tour).toBeHidden();
		expect((await saved).ok()).toBe(true);

		// Done is kept on the account, not only in this browser.
		await page.evaluate(() => localStorage.clear());
		await page.reload();
		await page.waitForTimeout(1500);
		await expect(tour).toBeHidden();

		await page.getByRole('button', { name: 'Account menu' }).click();
		await page.getByRole('menuitem', { name: 'Restart product tour' }).click();
		await expect(tour).toContainText('Welcome to Trioptix');
		await page.keyboard.press('Escape');
		await expect(tour).toBeHidden();
	});
});

test('Executive overview: four charts, a range filter and a table view', async ({ page }) => {
	await signInAdmin(page);
	await page.goto('/analytics');
	const section = page.locator('[data-tour="dashboard-charts"]');
	await expect(section.getByRole('heading', { name: 'Executive overview' })).toBeVisible();
	for (const title of ['Risk trend', 'Vulnerability aging', 'Patch compliance', 'Third parties by tier'])
		await expect(section.getByRole('heading', { name: title })).toBeVisible();

	await section.getByRole('link', { name: '12 months' }).click();
	await expect(page).toHaveURL(/range=365/);
	await expect(section.getByRole('link', { name: '12 months' })).toHaveAttribute('aria-current', 'true');

	// Each chart that has data draws an SVG and can show its numbers as a table instead.
	const trend = section.locator('section[aria-labelledby="exec-trend-title"]');
	const toTable = trend.getByRole('button', { name: 'Table' });
	if (await toTable.count()) {
		await expect(trend.locator('[role="img"] svg')).toBeVisible();
		await toTable.click();
		await expect(trend.getByRole('columnheader', { name: 'Above tolerance' })).toBeVisible();
		await expect(trend.getByRole('button', { name: 'Chart' })).toHaveAttribute('aria-pressed', 'true');
	} else {
		await expect(trend).toContainText('No risk scenarios yet');
	}
});
