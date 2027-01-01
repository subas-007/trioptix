/**
 * E2E-1: first run → domain → demo data. The stack already has its administrator (bootstrap), so
 * steps 1–2 are closed to visitors; step 3 loads the demo data and lands on a filled dashboard.
 */
import { expect, test } from '@playwright/test';

test('first run is closed once an administrator exists', async ({ page }) => {
	await page.context().clearCookies();
	await page.goto('/first-run');
	await expect(page.getByText('This instance already has an administrator.', { exact: false })).toBeVisible();
});

test('an administrator loads the demo data and sees it on the dashboard', async ({ page }) => {
	test.setTimeout(120_000);
	await page.goto('/login');
	await page.getByLabel('Email').fill(process.env.E2E_ADMIN_EMAIL ?? '');
	await page.getByLabel('Password').fill(process.env.E2E_ADMIN_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));

	await page.goto('/first-run?step=3');
	await expect(page.getByRole('heading', { name: 'Demo data' })).toBeVisible();
	await page.getByRole('button', { name: 'Load demo data' }).click();
	await page.waitForURL(/\/analytics/, { timeout: 90_000 });

	await expect(page.getByRole('heading', { name: 'Needs attention' })).toBeVisible();
	await expect(page.getByRole('link', { name: 'Demo – Baseline audit' })).toBeVisible();
	await expect(page.getByRole('link', { name: /Ransomware encrypts the database/ })).toBeVisible();
	// Every count with a list behind it opens that list, filtered.
	await page
		.getByRole('link', { name: /^Risks above tolerance/ })
		.first()
		.click();
	await expect(page).toHaveURL(/\/risk-scenarios\?high=true/);
	await expect(page.getByRole('table')).toContainText('Ransomware encrypts the database');
});
