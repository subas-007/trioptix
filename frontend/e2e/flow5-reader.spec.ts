/** E2E-5: a reader sees no edit buttons, and a direct PATCH through the proxy is refused (LG-23). */
import { expect, test } from '@playwright/test';
import { login, world } from './world.ts';

test('a reader cannot change what it can see', async ({ page }) => {
	const w = world();
	await login(page, w.users.reader);
	await page.goto(`/applied-controls/${w.control.id}`);
	await expect(page.getByRole('heading', { level: 1, name: w.control.name })).toBeVisible();
	await expect(page.getByRole('link', { name: 'Edit' })).toHaveCount(0);
	await expect(page.getByRole('button', { name: 'Delete' })).toHaveCount(0);

	await page.goto('/applied-controls');
	await expect(page.getByRole('link', { name: `View ${w.control.name}`, exact: true })).toBeVisible();
	await expect(page.getByRole('button', { name: /^Add/ })).toHaveCount(0);

	const status = await page.evaluate(async (id) => {
		const res = await fetch(`/fe-api/applied-controls/${id}/`, {
			method: 'PATCH',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ name: 'Changed by a reader' })
		});
		return res.status;
	}, w.control.id);
	expect(status).toBe(403);
});
