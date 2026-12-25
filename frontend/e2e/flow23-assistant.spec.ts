/**
 * R3-7: the assistant is off until an administrator switches it on with an API key; the page then
 * says what is sent to the model provider. No question is sent: that would reach the provider.
 * The answers themselves are tested in the backend with a scripted model.
 */
import { expect, test, type Page } from '@playwright/test';
import { adminApi } from './helpers.ts';

async function signInAdmin(page: Page) {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(process.env.E2E_ADMIN_EMAIL ?? '');
	await page.getByLabel('Password').fill(process.env.E2E_ADMIN_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

test('assistant: off until switched on with a key, and says what leaves Trioptix', async ({ page }) => {
	const api = await adminApi();
	const off = await api.patch('/api/assistant/settings/', { data: { enabled: false, api_key: '' } });
	expect(off.status(), await off.text()).toBe(200);

	try {
		await signInAdmin(page);
		await page.goto('/assistant');
		await expect(page.getByRole('heading', { name: 'The assistant is off' })).toBeVisible();
		await expect(page.getByTestId('assistant-notice')).toContainText('Anthropic');

		await page.getByRole('link', { name: 'AI assistant' }).click();
		await page.waitForURL('**/settings/assistant');
		await page.getByRole('checkbox', { name: 'Assistant on' }).check();
		await page.getByLabel('Model').selectOption('claude-sonnet-5-5');
		await page.getByLabel('Anthropic API key').fill('sk-ant-e2e-not-a-real-key-1234');
		await page.getByRole('button', { name: 'Save' }).click();
		await expect(page.getByText(/A key is set \(.*1234\)/)).toBeVisible();
		await expect(page.getByLabel('Anthropic API key')).toHaveValue('');

		const saved = (await (await api.get('/api/assistant/settings/')).json()) as Record<string, unknown>;
		expect(saved).toMatchObject({ enabled: true, model: 'claude-sonnet-5-5' });
		expect(JSON.stringify(saved)).not.toContain('sk-ant-e2e');

		await page.goto('/assistant');
		await expect(page.getByLabel('Your question')).toBeVisible();
		await expect(page.getByRole('button', { name: 'Send' })).toBeDisabled();
		await page.getByLabel('Your question').fill('Which controls are overdue?');
		await expect(page.getByRole('button', { name: 'Send' })).toBeEnabled();
	} finally {
		// The shared stack goes back to off, so no later run can reach the provider.
		await api.patch('/api/assistant/settings/', { data: { enabled: false, api_key: '' } });
		await api.dispose();
	}
});
