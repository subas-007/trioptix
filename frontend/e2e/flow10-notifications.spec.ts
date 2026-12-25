/**
 * R2-1 (docs/13 exit gate): an assignment started by the manager reaches the auditee in the bell,
 * on the notifications page and, when Mailpit runs beside the stack, by email; an administrator
 * adds a webhook, sees its secret once, and a test to an internal address is refused.
 */
import { expect, request, test } from '@playwright/test';
import { createAudit } from './helpers.ts';
import { login, pick, world } from './world.ts';

const MAILPIT = process.env.E2E_MAILPIT_URL ?? 'http://localhost:8025';

test('an assignment notifies the auditee in the app and by email', async ({ page }) => {
	const w = world();
	const name = `Notified audit ${w.run}`;
	await login(page, w.users.manager);
	await createAudit(page, w, name);
	await page.getByRole('main').getByRole('link', { name: 'Assignments', exact: true }).click();
	await page.waitForURL(/\/assignments$/);
	await pick(page, 'Assignees', w.users.auditee, w.users.auditee);
	await page.getByRole('combobox', { name: 'Assignees', exact: true }).press('Escape');
	await page
		.getByRole('group', { name: /Requirements/ })
		.getByRole('checkbox')
		.nth(0)
		.check();
	await page.getByRole('button', { name: 'Create assignment' }).click();
	await expect(page.getByText('Assignment created.')).toBeVisible();
	await page.getByRole('button', { name: 'Start', exact: true }).click();
	await expect(page.getByRole('button', { name: 'Back to draft' })).toBeVisible();

	// The auditee's bell counts it, lists it, and opens where it points.
	await login(page, w.users.auditee);
	const bell = page.getByRole('button', { name: /^Notifications, \d+ unread$/ });
	await expect(bell).toBeVisible();
	await bell.click();
	const item = page.getByRole('menuitem', { name: new RegExp(`New assignment: ${name}`) });
	await expect(item).toBeVisible();
	// The auditee already lands on My assignments, so wait for the read itself, not the address.
	const read = page.waitForResponse((r) => r.request().method() === 'POST' && r.url().endsWith('/read/'));
	await item.click();
	await read;
	await expect(page).toHaveURL(/\/my-assignments$/);

	// The notifications page has it, now read (no "Mark as read" for it).
	await page.goto('/notifications');
	await expect(page.getByText(`New assignment: ${name}`)).toBeVisible();
	await expect(page.getByRole('button', { name: `Mark as read: New assignment: ${name}` })).toHaveCount(0);

	// The email, when the stack sends mail to Mailpit (CI does; a plain `make up` has no mail).
	const mailpit = await request.newContext({ baseURL: MAILPIT });
	const up = await mailpit.get('/api/v1/info').catch(() => null);
	if (!up?.ok()) {
		test.info().annotations.push({ type: 'skipped', description: 'Mailpit not running: email not checked' });
		await mailpit.dispose();
		return;
	}
	await expect
		.poll(
			async () => {
				const res = await mailpit.get('/api/v1/search', {
					params: { query: `to:"${w.users.auditee}" subject:"New assignment: ${name}"` }
				});
				return ((await res.json()) as { messages_count: number }).messages_count;
			},
			{ timeout: 30_000 }
		)
		.toBe(1);
	await mailpit.dispose();
});

test('an administrator adds a webhook; internal addresses are refused', async ({ page }) => {
	const w = world();
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(process.env.E2E_ADMIN_EMAIL ?? '');
	await page.getByLabel('Password').fill(process.env.E2E_ADMIN_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));

	await page.goto('/settings');
	await page.getByRole('link', { name: /Webhooks/ }).click();
	await page.waitForURL(/\/settings\/webhooks$/);
	const hook = `SIEM ${w.run}`;
	// Without an event: refused in place.
	await page.getByLabel('Name').fill(hook);
	await page.getByLabel('Endpoint URL').fill('http://127.0.0.1:9/hook');
	await page.getByRole('button', { name: 'Add webhook' }).click();
	await expect(page.getByText('Choose at least one event.')).toBeVisible();
	await page.getByLabel('Assignment started').check();
	await page.getByRole('button', { name: 'Add webhook' }).click();
	const secret = page.getByLabel('Signing secret');
	await expect(secret).toBeVisible();
	expect((await secret.inputValue()).length).toBeGreaterThanOrEqual(32);

	const row = page.getByRole('row').filter({ hasText: hook });
	await row.getByRole('button', { name: `Send test: ${hook}` }).click();
	await expect(page.getByText(/^Test failed: .*internal address/)).toBeVisible();
	await row.getByRole('link', { name: hook }).click();
	await expect(page.getByRole('row').filter({ hasText: 'webhook.ping' })).toContainText('Failed');
});

test('a user turns off one kind of email and keeps the rest (R3-0)', async ({ page }) => {
	const w = world();
	await login(page, w.users.reader);
	await page.goto('/settings/preferences');
	const row = page.getByRole('row', { name: /Evidence expired/ });
	const email = row.getByRole('checkbox', { name: 'Evidence expired by email' });
	const inApp = row.getByRole('checkbox', { name: 'Evidence expired in the app' });
	await expect(email).toBeChecked();
	try {
		await email.uncheck();
		await page.getByRole('button', { name: 'Save', exact: true }).click();
		await expect(page.getByText('Preferences saved')).toBeVisible();
		await page.reload();
		await expect(email).not.toBeChecked();
		await expect(inApp).toBeChecked();
		await expect(
			page.getByRole('checkbox', { name: 'Assignment started by email', exact: true })
		).toBeChecked();
	} finally {
		await email.check();
		await page.getByRole('button', { name: 'Save', exact: true }).click();
		await expect(page.getByText('Preferences saved')).toBeVisible();
	}
});
