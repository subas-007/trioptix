/**
 * R3-2: a questionnaire sent by link is answered without an account, saved as a draft and
 * submitted, and its result is shown to the sender; an audit shared with an auditor opens
 * read-only by link and the view is logged.
 */
import { expect, test, type Page } from '@playwright/test';
import { adminApi, createAudit } from './helpers.ts';
import { world } from './world.ts';

async function signInAdmin(page: Page) {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(process.env.E2E_ADMIN_EMAIL ?? '');
	await page.getByLabel('Password').fill(process.env.E2E_ADMIN_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

test('a questionnaire link is answered, saved as a draft and submitted', async ({ page, browser }) => {
	const w = world();
	const api = await adminApi();
	const name = `Supplier security ${w.run}`;
	const created = await api.post('/api/questionnaires/', {
		data: {
			name,
			folder: w.domain.id,
			intro: 'A few questions about your security.',
			questions: [
				{
					id: 'mfa',
					text: 'Is MFA enforced for every account?',
					type: 'single',
					choices: [
						{ id: 'yes', label: 'Yes', result: 'compliant', score: 5 },
						{ id: 'no', label: 'No', result: 'non_compliant', score: 0 }
					]
				},
				{ id: 'notes', text: 'Anything to add?', type: 'text' }
			]
		}
	});
	expect(created.ok()).toBeTruthy();
	const { id } = (await created.json()) as { id: string };
	await api.dispose();

	await signInAdmin(page);
	await page.goto(`/questionnaires/${id}`);
	await expect(page.getByText('Is MFA enforced for every account?')).toBeVisible();
	await page.getByRole('textbox', { name: 'Recipient name', exact: true }).fill('Dana Vendor');
	await page.getByRole('button', { name: 'Send', exact: true }).click();
	const linkBox = page.getByRole('textbox', { name: 'Link to send' });
	await expect(linkBox).toBeVisible();
	const link = await linkBox.inputValue();
	expect(link).toMatch(/\/form\/[\w-]+$/);

	// The recipient has no account: a fresh browser context.
	const outside = await browser.newContext({ ignoreHTTPSErrors: true });
	const form = await outside.newPage();
	await form.goto(new URL(link).pathname);
	await expect(form.getByRole('heading', { name })).toBeVisible();
	await form
		.getByRole('group', { name: /Is MFA enforced for every account\?/ })
		.getByText('Yes', { exact: true })
		.click();
	await form.getByRole('button', { name: 'Save draft' }).click();
	await expect(form.getByText('Draft saved.', { exact: false })).toBeVisible();
	await form.reload();
	await form.getByRole('button', { name: 'Submit', exact: true }).click();
	await expect(form.getByText(/Submitted by Dana Vendor/)).toBeVisible();
	await expect(form.getByRole('button', { name: 'Submit', exact: true })).toHaveCount(0);
	await outside.close();

	// The sender sees it answered, with the result the answers give.
	await page.reload();
	const row = page.getByRole('row').filter({ hasText: 'Dana Vendor' });
	await expect(row).toContainText('Submitted');
	await expect(row).toContainText('Compliant');
	await row.getByRole('link', { name: 'Dana Vendor' }).click();
	await expect(page.getByRole('heading', { name: 'Answers' })).toBeVisible();
});

test('an audit shared with an auditor opens read-only by link and the view is logged', async ({
	page,
	browser
}) => {
	const w = world();
	await signInAdmin(page);
	const name = `Shared audit ${w.run}`;
	await createAudit(page, w, name);
	const share = page.getByRole('region', { name: 'Shared with auditors' });
	await share.getByRole('textbox', { name: 'Recipient name', exact: true }).fill('Ext Auditor');
	await share.getByRole('button', { name: 'Make link' }).click();
	const linkBox = share.getByRole('textbox', { name: 'Link to send' });
	await expect(linkBox).toBeVisible();
	const link = await linkBox.inputValue();
	expect(link).toMatch(/\/audit-share\/[\w-]+$/);

	const outside = await browser.newContext({ ignoreHTTPSErrors: true });
	const view = await outside.newPage();
	await view.goto(new URL(link).pathname);
	await expect(view.getByRole('heading', { name })).toBeVisible();
	await expect(view.getByText(/Shared read-only by/)).toBeVisible();
	await expect(view.getByRole('heading', { name: 'Summary' })).toBeVisible();
	await outside.close();

	await page.reload();
	const row = page
		.getByRole('region', { name: 'Shared with auditors' })
		.getByRole('row')
		.filter({ hasText: 'Ext Auditor' });
	await row.getByRole('button', { name: 'Log' }).click();
	const dialog = page.getByRole('dialog', { name: 'Access log' });
	await expect(dialog.getByText('Viewed')).toBeVisible();
});
