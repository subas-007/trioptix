/**
 * R3-4 (docs/14-R3-Plan.md): a Jira connection set up in the API hub, checked, and used from an
 * applied control. The stack has no Jira, so the stack's own backend stands in for it: the address
 * guard refuses it, and the check and the ticket both say so, with nothing created.
 */
import { expect, test, type Page } from '@playwright/test';
import { world } from './world.ts';

async function signInAdmin(page: Page) {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(process.env.E2E_ADMIN_EMAIL ?? '');
	await page.getByLabel('Password').fill(process.env.E2E_ADMIN_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

test('tickets: a Jira connection is checked, and a ticket from a control reports why it failed', async ({
	page
}) => {
	const w = world();
	await signInAdmin(page);
	const name = `Jira ${w.run}`;

	await page.goto('/integrations');
	await page.getByRole('button', { name: 'Add connection: Ticket systems' }).click();
	const drawer = page.locator('section[data-drawer]');
	await drawer.getByLabel('Name').fill(name);
	await drawer.getByLabel('System').selectOption({ label: 'Jira' });
	await drawer.getByLabel('Endpoint URL').fill('http://backend:8000');
	await drawer.getByLabel('Project key').fill('SEC');
	await drawer.getByRole('button', { name: 'Create and set up' }).click();
	await page.waitForURL(/\/integrations\/[0-9a-f-]{36}/);

	// Ticket settings instead of the field mapping; the check replaces the dry run.
	await expect(page.getByRole('heading', { name: 'Connection check' })).toBeVisible();
	await expect(page.getByLabel('Project key')).toHaveValue('SEC');
	await expect(page.getByRole('heading', { name: 'Field mapping' })).toHaveCount(0);
	await page.getByRole('button', { name: 'Check connection' }).first().click();
	await expect(page.getByTestId('ticket-check')).toContainText('internal address');

	await page.goto('/integrations');
	await expect(page.getByRole('listitem').filter({ hasText: name })).toContainText('Jira · SEC');

	// From the control: the ticket is refused upstream; the reason shows and no ticket is listed.
	await page.goto(`/applied-controls/${w.control.id}`);
	const panel = page.locator('section', { has: page.getByRole('heading', { name: 'Tickets', exact: true }) });
	await panel.getByLabel('Ticket system').selectOption({ label: name });
	await expect(panel.getByLabel('Summary')).toHaveValue(w.control.name);
	await panel.getByRole('button', { name: 'Open ticket' }).click();
	await expect(panel.getByRole('alert')).toContainText('internal address');
	await expect(panel.getByText('No tickets yet')).toBeVisible();
});
