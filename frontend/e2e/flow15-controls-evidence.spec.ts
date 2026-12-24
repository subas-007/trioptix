/**
 * R2-6 (docs/13 exit gate): policies have their own list; a Kanban move goes through the same
 * API and rights as the form; the calendar shows the ETA; an upload link lets someone without an
 * account add a version to that evidence only; the zip export downloads the evidence listed.
 */
import { expect, test } from '@playwright/test';
import { adminApi, dayFromToday } from './helpers.ts';
import { login, world } from './world.ts';

const PDF = Buffer.from('%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n');

test('policies, Kanban, calendar, an upload link and the zip export', async ({ page, browser }) => {
	const w = world();
	const api = await adminApi();
	const policy = `Policy card ${w.run}`;
	const eta = dayFromToday(20); // beyond any clock shift of the other flows
	const created = await api.post('/api/applied-controls/', {
		data: { name: policy, folder: w.domain.id, category: 'policy', status: 'to_do', eta }
	});
	expect(created.status(), await created.text()).toBe(201);
	const control = (await created.json()) as { id: string };
	const evidenceName = `Requested evidence ${w.run}`;
	const ev = await api.post('/api/evidences/', { data: { name: evidenceName, folder: w.domain.id } });
	expect(ev.status(), await ev.text()).toBe(201);
	const evidence = (await ev.json()) as { id: string };

	await login(page, w.users.analyst);

	// Policies: applied controls of category policy, on their own list.
	await page.goto(`/policies?search=${encodeURIComponent(policy)}`);
	await expect(page.getByRole('link', { name: `View ${policy}`, exact: true })).toBeVisible();

	// Kanban: a move is a normal change of status, through the API.
	await page.goto('/kanban?category=policy');
	const card = page.getByRole('listitem').filter({ hasText: policy });
	await expect(page.locator('section', { has: card }).getByRole('heading')).toContainText('To do');
	await page.getByLabel(`Status of ${policy}`).selectOption('in_progress');
	await expect(page.getByText('Changes saved.')).toBeVisible();
	await expect(page.locator('section', { has: card }).getByRole('heading')).toContainText('In progress');
	const after = (await (await api.get(`/api/applied-controls/${control.id}/`)).json()) as { status: string };
	expect(after.status).toBe('in_progress');

	// Calendar: the ETA shows in its month.
	await page.goto(`/calendar?month=${eta.slice(0, 7)}`);
	await expect(page.locator('a:visible', { hasText: policy }).first()).toBeVisible();

	// An upload link, used by someone without an account.
	await page.goto(`/evidences/${evidence.id}`);
	await page.getByLabel('What you need').fill('The signed copy, please.');
	await page.getByRole('button', { name: 'Create link' }).click();
	const link = await page.getByRole('textbox', { name: 'Upload link' }).inputValue();
	expect(link).toContain('/evidence-upload/');
	const { baseURL, ignoreHTTPSErrors } = test.info().project.use;
	const guest = await browser.newContext({ baseURL, ignoreHTTPSErrors });
	try {
		const outside = await guest.newPage();
		await outside.goto(new URL(link).pathname);
		await expect(outside.getByText(evidenceName)).toBeVisible();
		await outside.getByLabel('Your name or email').fill('Pat Supplier');
		await outside
			.locator('input[type="file"]')
			.setInputFiles({ name: 'signed.pdf', mimeType: 'application/pdf', buffer: PDF });
		await outside.getByRole('button', { name: 'Send file' }).click();
		await expect(outside.getByText('signed.pdf received. Thank you.')).toBeVisible();
	} finally {
		await guest.close();
	}
	await page.reload();
	await expect(page.getByText('Sent by Pat Supplier through an upload link')).toBeVisible();

	// The zip holds the evidence the list shows.
	await page.goto(`/evidences?search=${encodeURIComponent(evidenceName)}`);
	const download = page.waitForEvent('download');
	await page.getByRole('link', { name: 'Export zip' }).click();
	const file = await download;
	expect(file.suggestedFilename()).toMatch(/\.zip$/);
	const { readFileSync } = await import('node:fs');
	const bytes = readFileSync(await file.path());
	expect(bytes.subarray(0, 2).toString()).toBe('PK');
	expect(bytes.includes(Buffer.from('manifest.csv'))).toBe(true);
	expect(bytes.includes(Buffer.from('signed.pdf'))).toBe(true);
	await api.dispose();
});
