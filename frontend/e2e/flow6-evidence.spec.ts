/** E2E-6 (Spec §14): upload evidence from a requirement, download it back unchanged. */
import { expect, test } from '@playwright/test';
import { createAudit } from './helpers.ts';
import { login, world } from './world.ts';

const PDF = Buffer.from('%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n');

test('upload and download an evidence file', async ({ page }) => {
	const w = world();
	await login(page, w.users.analyst);
	await createAudit(page, w, `Evidence audit ${w.run}`);
	await page.locator('a[href^="/requirement-assessments/"]').first().click();
	await page.getByRole('button', { name: 'Upload new evidence' }).click();
	const dialog = page.locator('section[data-drawer]');
	const name = `Signed policy ${w.run}`;
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(name);
	await dialog
		.locator('input[type="file"]')
		.setInputFiles({ name: 'policy.pdf', mimeType: 'application/pdf', buffer: PDF });
	await dialog.getByRole('button', { name: 'Upload' }).click();
	await expect(dialog).toBeHidden();
	// The upload linked it already; saving keeps the link and lists it.
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText('Changes saved.')).toBeVisible();
	await page.getByRole('link', { name }).click();
	const download = page.waitForEvent('download');
	await page.getByRole('link', { name: 'policy.pdf' }).click();
	const file = await download;
	expect(file.suggestedFilename()).toBe('policy.pdf');
	const path = await file.path();
	const { readFileSync } = await import('node:fs');
	expect(readFileSync(path).equals(PDF)).toBe(true);
	// A file the app refuses (LG-16): HTML named .pdf, as a new revision.
	await page.locator('input[type="file"]').setInputFiles({
		name: 'invoice.pdf',
		mimeType: 'application/pdf',
		buffer: Buffer.from('<html><script>alert(1)</script></html>')
	});
	await page.getByRole('button', { name: 'Upload' }).click();
	await expect(page.getByText('This kind of file is not accepted')).toBeVisible();
});
