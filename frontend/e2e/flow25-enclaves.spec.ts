/**
 * P1-2 (docs/15 exit gate): an administrator creates an enclave inside a domain and gives one person
 * a role on it. That person's records there stay hidden from a reader of the parent domain, who
 * still sees that the enclave exists.
 */
import { expect, test, type Page } from '@playwright/test';
import { adminApi } from './helpers.ts';
import { login, pick, world } from './world.ts';

async function adminLogin(page: Page) {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(process.env.E2E_ADMIN_EMAIL ?? '');
	await page.getByLabel('Password').fill(process.env.E2E_ADMIN_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

test('an enclave keeps its records from the roles of the domain above it', async ({ page }) => {
	const w = world();
	const enclave = `Deal room ${w.run}`;
	const control = `Deal data room ${w.run}`;

	// The administrator creates the enclave in the test domain; its page says what it is.
	await adminLogin(page);
	await page.goto('/folders');
	await page.getByRole('button', { name: 'Add domain' }).first().click();
	const dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(enclave);
	await pick(dialog, 'Parent', w.domain.name, w.domain.name);
	await dialog.getByLabel('Type').selectOption({ label: 'Enclave' });
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeHidden();
	await page.getByRole('link', { name: `View ${enclave}`, exact: true }).click();
	await expect(page.getByRole('heading', { level: 1, name: enclave })).toBeVisible();
	await expect(page.getByRole('status').filter({ hasText: 'This is an enclave.' })).toBeVisible();

	// Only the administrator gives a role on it: the analyst joins its Analyst group.
	const admin = await adminApi();
	const folders = (await (await admin.get(`/api/folders/?search=${encodeURIComponent(enclave)}`)).json()) as {
		results: { id: string; content_type: string }[];
	};
	expect(folders.results[0]?.content_type).toBe('EN');
	const groups = (await (
		await admin.get(`/api/user-groups/?folder=${folders.results[0]!.id}&limit=50`)
	).json()) as { results: { id: string; name: string }[] };
	const analysts = groups.results.find((g) => g.name.endsWith('- Analyst'));
	const users = (await (
		await admin.get(`/api/users/?search=${encodeURIComponent(w.users.analyst)}`)
	).json()) as { results: { id: string; email: string }[] };
	const analyst = users.results.find((u) => u.email === w.users.analyst);
	expect(
		(
			await admin.post(`/api/user-groups/${analysts!.id}/members/`, {
				data: { add: [analyst!.id], remove: [] }
			})
		).ok()
	).toBe(true);
	await admin.dispose();

	// The analyst adds a control in the enclave.
	await login(page, w.users.analyst);
	await page.goto('/applied-controls');
	await page
		.getByRole('button', { name: /^Add applied control/i })
		.first()
		.click();
	const add = page.locator('section[data-drawer]');
	await add.getByRole('textbox', { name: 'Name', exact: true }).fill(control);
	await pick(add, 'Domain', enclave.slice(0, 9), enclave);
	await add.getByRole('button', { name: 'Save' }).click();
	await expect(add).toBeHidden();
	await page.goto(`/applied-controls?search=${encodeURIComponent(control)}`);
	await expect(page.getByRole('link', { name: `View ${control}`, exact: true })).toBeVisible();

	// A reader of the parent domain sees the enclave, not the control.
	await login(page, w.users.reader);
	await page.goto(`/folders?search=${encodeURIComponent(enclave)}`);
	await expect(page.getByRole('link', { name: `View ${enclave}`, exact: true })).toBeVisible();
	await page.goto(`/applied-controls?search=${encodeURIComponent(control)}`);
	await expect(page.getByText('Nothing matches these filters.')).toBeVisible();
	await expect(page.getByRole('link', { name: `View ${control}`, exact: true })).toHaveCount(0);
});
