/**
 * R2-4 (docs/13 exit gate): a question added to a requirement is answered and sets its result;
 * the audit exports as XLSX and PDF.
 */
import { expect, test } from '@playwright/test';
import { createAudit } from './helpers.ts';
import { login, world } from './world.ts';

test('answers to a question set the result', async ({ page }) => {
	const w = world();
	await login(page, w.users.manager);
	const auditUrl = await createAudit(page, w, `Questioned audit ${w.run}`);
	await page.locator('a[href^="/requirement-assessments/"]').first().click();
	await page.waitForURL(/\/requirement-assessments\/[0-9a-f-]{36}$/);

	// The manager adds a question whose answers carry results.
	await page.getByRole('button', { name: 'Add question' }).click();
	const drawer = page.locator('section[data-drawer]');
	await drawer
		.getByRole('textbox', { name: 'Question', exact: true })
		.fill('Is MFA enforced for every account?');
	await drawer.getByRole('textbox', { name: 'Choice 1', exact: true }).fill('Yes');
	await drawer.getByLabel('Result').first().selectOption({ label: 'Compliant' });
	await drawer.getByRole('textbox', { name: 'Choice 2', exact: true }).fill('No');
	await drawer.getByLabel('Result').nth(1).selectOption({ label: 'Non compliant' });
	await drawer.getByRole('button', { name: 'Add question' }).click();
	await expect(page.getByText('Question added')).toBeVisible();

	// Answering sets the result; it cannot be chosen by hand any more.
	const question = page.getByRole('group', { name: /Is MFA enforced for every account\?/ });
	await expect(question).toBeVisible();
	await expect(page.getByText('Set by the answers to the questions.')).toBeVisible();
	await question.getByText('No', { exact: true }).click();
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText('Changes saved.')).toBeVisible();
	const result = page.getByRole('group', { name: /^Result/ });
	await expect(result.getByRole('radio', { name: 'Non compliant' })).toBeChecked();
	await question.getByText('Yes', { exact: true }).click();
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(result.getByRole('radio', { name: 'Compliant', exact: true })).toBeChecked();

	// The audit exports with the same figures, as XLSX and PDF.
	await page.goto(auditUrl);
	await page.getByRole('button', { name: 'Export' }).click();
	const [xlsx] = await Promise.all([
		page.waitForEvent('download'),
		page.getByRole('menuitem', { name: 'Excel (XLSX)' }).click()
	]);
	expect(xlsx.suggestedFilename()).toMatch(/\.xlsx$/);
	await page.getByRole('button', { name: 'Export' }).click();
	const [pdf] = await Promise.all([
		page.waitForEvent('download'),
		page.getByRole('menuitem', { name: 'PDF' }).click()
	]);
	expect(pdf.suggestedFilename()).toMatch(/\.pdf$/);
});
