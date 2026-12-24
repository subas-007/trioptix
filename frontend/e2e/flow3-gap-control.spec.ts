/** E2E-3: a gap becomes a linked to-do control. */
import { expect, test, type Page } from '@playwright/test';
import { adminApi, createAudit, dayFromToday } from './helpers.ts';
import { login, world } from './world.ts';

test('create a control from a gap', async ({ page }) => {
	const w = world();
	await login(page, w.users.analyst);
	await createAudit(page, w, `Gap audit ${w.run}`);
	await page.locator('a[href^="/requirement-assessments/"]').first().click();
	await page.getByRole('radio', { name: 'Non compliant', exact: true }).check({ force: true });
	await page.getByRole('button', { name: 'Create control from gap' }).click();
	const dialog = page.locator('section[data-drawer]');
	const control = `Remediate ${w.run}`;
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(control);
	await dialog.getByLabel('ETA').fill('2020-01-31');
	await dialog.getByRole('button', { name: 'Create and link' }).click();
	await expect(dialog).toBeHidden();
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText('Changes saved.')).toBeVisible();
	await page.getByRole('link', { name: control }).click();
	await expect(page.getByText('To do', { exact: true })).toBeVisible();
	await expect(page.getByText('(overdue)')).toBeVisible();
	await expect(page.getByRole('table')).toContainText('Non compliant');
});

/** E2E-3, dashboard part: a control due soon shows as overdue once the date passes (ADR-0006 clock). */
test('a control appears overdue on the dashboard after a date change', async ({ page }) => {
	const w = world();
	const admin = await adminApi();
	const clock = await admin.get('/api/settings/clock/');
	test.skip(clock.status() === 404, 'E2E_CLOCK_ENABLED is off on this stack.');
	const name = `Due soon ${w.run}`;
	const created = await admin.post('/api/applied-controls/', {
		data: { name, folder: w.domain.id, eta: dayFromToday(3) }
	});
	expect(created.ok()).toBe(true);
	try {
		await login(page, w.users.analyst);
		await page.goto('/applied-controls?overdue=true');
		await expect(page.getByRole('link', { name })).toHaveCount(0);
		await page.goto('/analytics');
		const before = Number(await overdueTile(page).locator('span').last().textContent());

		expect((await admin.post('/api/settings/clock/', { data: { offset_days: 5 } })).ok()).toBe(true);
		await page.goto('/analytics');
		await expect(overdueTile(page).locator('span').last()).toHaveText(String(before + 1));
		await overdueTile(page).click();
		await expect(page).toHaveURL(/overdue=true/);
		await expect(page.getByRole('link', { name: `View ${name}`, exact: true })).toBeVisible();
	} finally {
		await admin.post('/api/settings/clock/', { data: { offset_days: 0 } });
		await admin.dispose();
	}
});

function overdueTile(page: Page) {
	return page.getByRole('link', { name: /^Overdue controls/ }).first();
}
