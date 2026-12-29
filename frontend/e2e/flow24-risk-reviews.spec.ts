/**
 * P1-1 (docs/15 exit gate): a risk assessment goes into review, its reviewer asks for changes, a
 * scenario edit makes the review out of date, and the next round's validation lets it be done.
 */
import { expect, test } from '@playwright/test';
import { adminApi } from './helpers.ts';
import { login, world } from './world.ts';

test('a risk assessment review goes from changes requested to validated', async ({ page }) => {
	const w = world();
	const admin = await adminApi();
	const users = (await (
		await admin.get(`/api/users/?search=${encodeURIComponent(w.users.manager)}`)
	).json()) as {
		results: { id: string; email: string }[];
	};
	const manager = users.results.find((u) => u.email === w.users.manager);
	expect(manager).toBeTruthy();
	const name = `Reviewed risks ${w.run}`;
	const created = await admin.post('/api/risk-assessments/', {
		data: { name, perimeter: w.perimeter.id, risk_matrix: w.matrix.id, reviewers: [manager!.id] }
	});
	expect(created.ok()).toBe(true);
	const id = ((await created.json()) as { id: string }).id;
	const scenario = await admin.post('/api/risk-scenarios/', {
		data: { name: `Lost laptop ${w.run}`, risk_assessment: id }
	});
	expect(scenario.ok()).toBe(true);
	const scenarioId = ((await scenario.json()) as { id: string }).id;
	const status = (value: string) => admin.patch(`/api/risk-assessments/${id}/`, { data: { status: value } });
	expect((await status('in_review')).ok()).toBe(true);

	// The reviewer sees the review waiting and asks for changes, saying what.
	await login(page, w.users.manager);
	await page.goto(`/risk-assessments/${id}`);
	const reviews = page.getByRole('region', { name: 'Reviews' });
	await expect(reviews.getByText('Waiting for review')).toBeVisible();
	await page.getByRole('button', { name: 'Request changes' }).click();
	const dialog = page.getByRole('dialog', { name: 'Request changes' });
	await dialog.getByLabel('Observation').fill('Rate the residual risk of the laptop scenario.');
	await dialog.getByRole('button', { name: 'Request changes' }).click();
	await expect(dialog).toBeHidden();
	await expect(reviews.getByText('Changes requested')).toBeVisible();
	await expect(reviews.getByText('Rate the residual risk of the laptop scenario.')).toBeVisible();

	// Done waits for the reviewer.
	const refused = await status('done');
	expect(refused.status()).toBe(400);
	expect(JSON.stringify(await refused.json())).toContain(w.users.manager);

	// A scenario edit makes the review out of date; the next round asks the reviewer again.
	expect(
		(
			await admin.patch(`/api/risk-scenarios/${scenarioId}/`, { data: { description: 'Residual rated.' } })
		).ok()
	).toBe(true);
	await page.reload();
	await expect(reviews.getByText('Out of date')).toBeVisible();
	await expect(page.getByRole('button', { name: 'Validate risk assessment' })).toHaveCount(0);
	expect((await status('in_progress')).ok()).toBe(true);
	expect((await status('in_review')).ok()).toBe(true);
	await page.reload();
	await page.getByRole('button', { name: 'Validate risk assessment' }).click();
	const validate = page.getByRole('dialog', { name: 'Validate risk assessment' });
	await validate.getByRole('button', { name: 'Validate risk assessment' }).click();
	await expect(validate).toBeHidden();
	await expect(reviews.getByText('Validated')).toBeVisible();
	await expect(page.getByRole('button', { name: 'Validate risk assessment' })).toHaveCount(0);

	expect((await status('done')).ok()).toBe(true);
	await admin.dispose();
});
