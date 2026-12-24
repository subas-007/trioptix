/**
 * R2-3 (docs/13 exit gate): an analyst asks for a risk to be accepted, the named approver accepts it
 * with a justification, and the scenario shows it is accepted; an incident keeps a timeline.
 */
import { expect, test } from '@playwright/test';
import { adminApi, dayFromToday } from './helpers.ts';
import { login, pick, PASSWORD, world } from './world.ts';

test('a risk acceptance goes from request to acceptance', async ({ page }) => {
	const w = world();
	const admin = await adminApi();
	// The approver: a member of the domain's Approver group.
	const approver = `approver-${w.run}@e2e.test`;
	const user = await admin.post('/api/users/', {
		data: { email: approver, password: PASSWORD, first_name: 'approver' }
	});
	expect(user.ok()).toBe(true);
	const groups = (await (await admin.get(`/api/user-groups/?folder=${w.domain.id}&limit=50`)).json()) as {
		results: { id: string; name: string }[];
	};
	const group = groups.results.find((g) => g.name.endsWith('- Approver'));
	expect(group).toBeTruthy();
	const userId = ((await user.json()) as { id: string }).id;
	expect(
		(await admin.post(`/api/user-groups/${group!.id}/members/`, { data: { add: [userId], remove: [] } })).ok()
	).toBe(true);
	// A scenario to accept.
	const assessment = await admin.post('/api/risk-assessments/', {
		data: { name: `Acceptance review ${w.run}`, perimeter: w.perimeter.id, risk_matrix: w.matrix.id }
	});
	expect(assessment.ok()).toBe(true);
	const scenarioName = `Legacy VPN ${w.run}`;
	const scenario = await admin.post('/api/risk-scenarios/', {
		data: { name: scenarioName, risk_assessment: ((await assessment.json()) as { id: string }).id }
	});
	expect(scenario.ok()).toBe(true);
	const scenarioId = ((await scenario.json()) as { id: string }).id;
	await admin.dispose();

	// The analyst drafts the acceptance and submits it to the approver.
	const name = `Accept VPN risk ${w.run}`;
	await login(page, w.users.analyst);
	await page.goto('/risk-acceptances');
	await page
		.getByRole('button', { name: /^Add risk acceptance/i })
		.first()
		.click();
	const dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(name);
	await pick(dialog, 'Domain', w.domain.name, w.domain.name);
	await pick(dialog, 'Risk scenarios', scenarioName.slice(0, 10), scenarioName);
	await dialog.getByRole('combobox', { name: 'Risk scenarios', exact: true }).press('Escape');
	await pick(dialog, 'Approver', approver, approver);
	await dialog.getByLabel('Expiry date').fill(dayFromToday(90));
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeHidden();
	await page.getByRole('link', { name: `View ${name}`, exact: true }).click();
	await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
	await page.getByRole('button', { name: 'Submit for approval' }).click();
	await expect(page.getByText('Submitted', { exact: true }).first()).toBeVisible();
	await expect(page.getByRole('button', { name: 'Submit for approval' })).toBeHidden();
	const href = page.url();

	// The approver accepts it with a justification.
	await login(page, approver);
	await page.goto(href);
	await page.getByRole('button', { name: 'Accept risk' }).click();
	const modal = page.getByRole('dialog', { name: 'Accept risk' });
	await modal.getByLabel('Justification').fill('Replaced next quarter; compensating MFA in place.');
	await modal.getByRole('button', { name: 'Accept risk' }).click();
	await expect(modal).toBeHidden();
	await expect(page.getByText('Accepted', { exact: true }).first()).toBeVisible();
	await expect(page.getByText('Replaced next quarter; compensating MFA in place.')).toBeVisible();

	// The scenario links to the acceptance.
	await page.goto(`/risk-scenarios/${scenarioId}`);
	await expect(page.getByRole('link', { name, exact: true })).toBeVisible();
});

test('an incident keeps a timeline of what happened', async ({ page }) => {
	const w = world();
	const name = `Phishing wave ${w.run}`;
	await login(page, w.users.analyst);
	await page.goto('/incidents');
	await page
		.getByRole('button', { name: /^Add incident/i })
		.first()
		.click();
	const dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(name);
	await pick(dialog, 'Domain', w.domain.name, w.domain.name);
	await dialog.getByLabel('Severity').selectOption({ label: 'Major' });
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeHidden();
	await page.getByRole('link', { name: `View ${name}`, exact: true }).click();
	await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();

	const timeline = page.getByRole('region', { name: 'Timeline' });
	await expect(timeline.getByRole('cell', { name: 'Detection', exact: true })).toBeVisible();
	await timeline.getByLabel('Type').selectOption({ label: 'Mitigation' });
	await timeline.getByRole('textbox', { name: 'Entry', exact: true }).fill('Blocked the sender domain');
	await timeline.getByRole('button', { name: 'Add entry' }).click();
	await expect(page.getByText('Entry added')).toBeVisible();
	await expect(timeline.getByText('Blocked the sender domain')).toBeVisible();
});
