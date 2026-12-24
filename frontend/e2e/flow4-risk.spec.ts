/** E2E-4: asset → risk scenario → the heatmap updates (Spec §14, FR-UI-04). */
import { expect, test } from '@playwright/test';
import { login, pick, world } from './world.ts';

test('a rated scenario shows in its heatmap cell', async ({ page }) => {
	const w = world();
	await login(page, w.users.analyst);
	const asset = `Order database ${w.run}`;
	const assessment = `Risk review ${w.run}`;
	const scenario = `Data theft ${w.run}`;

	// A primary asset with a security objective.
	await page.goto('/assets');
	await page
		.getByRole('button', { name: /^Add asset/i })
		.first()
		.click();
	let dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(asset);
	await pick(dialog, 'Domain', w.domain.name, w.domain.name);
	await dialog.getByLabel('Type').selectOption({ label: 'Primary' });
	await expect(dialog.getByLabel('Confidentiality')).toBeVisible();
	await dialog.getByLabel('Confidentiality').selectOption({ index: 4 });
	await dialog.getByLabel('RPO (hours)').fill('4');
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeHidden();

	// A risk assessment on the demo matrix.
	await page.goto('/risk-assessments');
	await page
		.getByRole('button', { name: /^Add risk assessment/i })
		.first()
		.click();
	dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(assessment);
	await pick(dialog, 'Perimeter', w.perimeter.name, w.perimeter.name);
	await pick(dialog, 'Risk matrix', w.matrix.name.slice(0, 4), w.matrix.name);
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeHidden();
	await page.getByRole('link', { name: `View ${assessment}`, exact: true }).click();
	await expect(page.getByRole('heading', { level: 1, name: assessment })).toBeVisible();
	await expect(page.getByText('No risk scenarios yet')).toBeVisible();

	// A scenario, opened in its editor straight after it is added.
	await page.getByRole('button', { name: 'Add risk scenario' }).click();
	dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(scenario);
	await dialog.getByRole('button', { name: 'Save' }).click();
	await page.waitForURL(/\/risk-scenarios\/[0-9a-f-]{36}$/);

	await pick(page, 'Assets', asset.slice(0, 8), asset);
	const current = page.getByRole('group', { name: 'Current' });
	await current.getByLabel('Probability').selectOption({ label: 'Likely' });
	await current.getByLabel('Impact').selectOption({ label: 'Major' });
	await expect(current.getByText('High', { exact: true })).toBeVisible(); // the live preview
	const residual = page.getByRole('group', { name: 'Residual' });
	await residual.getByLabel('Probability').selectOption({ label: 'Almost certain' });
	await residual.getByLabel('Impact').selectOption({ label: 'Severe' });
	await expect(
		page.getByText('The residual level is above the current level.', { exact: false })
	).toBeVisible();
	await residual.getByLabel('Probability').selectOption({ label: 'Unlikely' });
	await residual.getByLabel('Impact').selectOption({ label: 'Minor' });
	await expect(
		page.getByText('The residual level is above the current level.', { exact: false })
	).toBeHidden();
	await page.keyboard.press('Control+s');
	await expect(page.getByText('Changes saved.')).toBeVisible();

	// Release 3: a FAIR analysis beside the rating, with its own form; a wrong range is caught in place.
	const fair = page.getByRole('region', { name: 'Quantitative analysis (FAIR)' });
	await expect(fair.getByText('No quantitative analysis yet.')).toBeVisible();
	await fair.getByRole('button', { name: 'Add estimates' }).click();
	const lef = fair.getByRole('group', { name: 'Loss events a year', exact: true });
	await lef.getByLabel('Minimum').fill('2');
	await lef.getByLabel('Most likely').fill('1');
	await lef.getByLabel('Maximum').fill('3');
	const perEvent = fair.getByRole('group', { name: 'Loss per event', exact: true });
	await perEvent.getByLabel('Minimum').fill('10000');
	await perEvent.getByLabel('Most likely').fill('50000');
	await perEvent.getByLabel('Maximum').fill('200000');
	await fair.getByRole('button', { name: 'Run analysis' }).click();
	await expect(lef.getByText(/The minimum cannot be above the most likely value/)).toBeVisible();
	// Under a loaded full run the box once kept its old value: retype until it holds and the message clears.
	await expect(async () => {
		await lef.getByLabel('Minimum').fill('0.5');
		await expect(lef.getByLabel('Minimum')).toHaveValue('0.5', { timeout: 1000 });
		await expect(lef.getByText(/The minimum cannot be above the most likely value/)).toBeHidden({
			timeout: 1000
		});
	}).toPass({ timeout: 10000 });
	await fair.getByRole('button', { name: 'Run analysis' }).click();
	await expect(page.getByText('Analysis updated.')).toBeVisible();
	await expect(fair.getByText('Expected annual loss')).toBeVisible();
	await expect(fair.getByRole('img', { name: /Loss exceedance curve/ })).toBeVisible();
	await fair.getByRole('button', { name: 'Table' }).click();
	await expect(fair.getByRole('columnheader', { name: 'Annual loss' })).toBeVisible();

	// The assessment's heatmap counts it in its cell; the cell filters the list.
	await page.getByRole('link', { name: assessment }).first().click();
	const cell = page.getByRole('button', { name: /^1 High: probability Likely, impact Major/ });
	await expect(cell).toBeVisible();
	await expect(page.getByRole('heading', { name: 'Quantified risk (FAIR)' })).toBeVisible();
	await expect(page.getByText('1 of 1 scenarios have a quantitative analysis.')).toBeVisible();
	await cell.click();
	await expect(cell).toHaveAttribute('aria-pressed', 'true');
	await expect(page.getByRole('list', { name: 'Active filters' })).toContainText('probability Likely');
	await expect(page.getByRole('link', { name: scenario })).toBeVisible();

	// The asset lists the scenario that concerns it.
	await page.goto('/assets');
	await page.getByRole('link', { name: `View ${asset}`, exact: true }).click();
	await expect(page.getByRole('link', { name: /R-\d+/ }).first()).toBeVisible();
	await expect(page.getByText(scenario)).toBeVisible();
});
