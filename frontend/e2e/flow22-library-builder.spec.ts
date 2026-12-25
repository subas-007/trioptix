/**
 * R3-6 (docs/14-R3-Plan.md exit gate): an administrator writes a framework in the library builder,
 * sees what blocks publishing, fixes it, and publishes it as a stored library.
 */
import { expect, test, type Page } from '@playwright/test';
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

test('library builder: a framework written in the app is published as a library', async ({ page }) => {
	const w = world();
	const api = await adminApi();
	const name = `Built framework ${w.run}`;

	await signInAdmin(page);
	await page.goto('/libraries');
	const builder = page.locator('section', { has: page.getByRole('heading', { name: 'Library builder' }) });
	await builder.getByLabel('Name').fill(name);
	await builder.getByLabel('Provider').fill('E2E');
	await builder.getByRole('button', { name: 'New library' }).click();
	await page.waitForURL(/\/libraries\/drafts\/[0-9a-f-]{36}/);

	// A section with one requirement under it, and a reference control the requirement uses.
	await page.getByRole('button', { name: 'Add section' }).click();
	const tree = page.getByTestId('draft-tree');
	await tree.getByLabel('Reference').nth(0).fill('A');
	await tree.getByLabel('Name').nth(0).fill('Governance');
	await tree.getByRole('checkbox', { name: 'Assessable' }).nth(0).uncheck();
	await page.getByRole('button', { name: 'Add a requirement under A' }).click();
	await tree.getByLabel('Reference').nth(1).fill('A.1');
	await tree.getByLabel('Name').nth(1).fill('A policy is approved');
	const save = page.getByRole('button', { name: 'Save', exact: true });
	await save.click();
	await expect(page.getByText('All changes saved.')).toBeVisible();

	// A reference control with no name is a problem the upload's checks name; publishing waits.
	await page.getByRole('button', { name: 'Add control' }).click();
	await save.click();
	await expect(page.getByText('All changes saved.')).toBeVisible();
	await expect(page.getByTestId('draft-problems')).toBeVisible();
	const publish = page.getByRole('button', { name: 'Publish' });
	await expect(publish).toBeDisabled();

	const controls = page.locator('section', {
		has: page.getByRole('heading', { name: 'Reference controls' })
	});
	await controls.getByLabel('Name').fill('Information security policy');
	const details = tree.getByRole('button', { name: 'Details A.1' });
	if ((await details.getAttribute('aria-expanded')) !== 'true') await details.click();
	await tree.getByRole('checkbox', { name: /RC1 Information security policy/ }).check();
	await save.click();
	await expect(page.getByText('All changes saved.')).toBeVisible();
	await expect(page.getByTestId('draft-problems')).toHaveCount(0);

	await publish.click();
	await expect(page.getByRole('status').filter({ hasText: 'Published as version 1' })).toBeVisible();

	const stored = await api.get(`/api/stored-libraries/?search=${encodeURIComponent(name)}`);
	const rows = ((await stored.json()) as { results: { name: string; version: number }[] }).results;
	expect(rows.map((r) => [r.name, r.version])).toEqual([[name, 1]]);
});
