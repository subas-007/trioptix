/**
 * Release 3 (docs/CHANGELOG.md): the bundled frameworks are offered on the Libraries page, and a
 * licensed framework's template downloads as an Excel workbook.
 */
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';

test('libraries: bundled frameworks and an import-kit template', async ({ page }) => {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(process.env.E2E_ADMIN_EMAIL ?? '');
	await page.getByLabel('Password').fill(process.env.E2E_ADMIN_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));

	await page.goto('/libraries');
	const list = page.getByRole('region', { name: 'Stored libraries' });
	await expect(list.getByText('NIST Cybersecurity Framework (CSF) 2.0').first()).toBeVisible();
	await expect(list.getByText(/^NIST SP 800-53 Rev\. 5/).first()).toBeVisible();
	await expect(list.getByText('HIPAA', { exact: false }).first()).toBeVisible();

	const templates = page.getByRole('region', { name: 'Templates for licensed frameworks' });
	const [download] = await Promise.all([
		page.waitForEvent('download'),
		templates.getByRole('link', { name: /^Download template: ISO\/IEC 27001/ }).click()
	]);
	expect(download.suggestedFilename()).toMatch(/\.xlsx$/);
	const bytes = readFileSync((await download.path())!);
	expect(bytes.subarray(0, 2).toString('latin1')).toBe('PK'); // a zip: an Excel workbook
});
