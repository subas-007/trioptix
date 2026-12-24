/**
 * R2-7 (docs/13 exit gate): the audit report downloads as XLSX and PDF; an X-ray finding opens
 * its object; the interface switches to French and back.
 */
import { expect, test } from '@playwright/test';
import { adminApi, createAudit } from './helpers.ts';
import { login, world } from './world.ts';

test('audit report, X-ray link and French', async ({ page }) => {
	const w = world();
	const api = await adminApi();
	const name = `X-ray control ${w.run}`;
	const created = await api.post('/api/applied-controls/', {
		data: { name, folder: w.domain.id, status: 'to_do' }
	});
	expect(created.status(), await created.text()).toBe(201);
	const control = (await created.json()) as { id: string };
	await api.dispose();

	await login(page, w.users.analyst);

	// The report: both files download from the audit's Export menu.
	await createAudit(page, w, `Report audit ${w.run}`);
	for (const [label, ext] of [
		['Excel (XLSX)', '.xlsx'],
		['PDF', '.pdf']
	] as const) {
		await page.getByRole('button', { name: 'Export', exact: true }).click();
		const download = page.waitForEvent('download');
		await page.getByRole('menuitem', { name: label }).click();
		expect((await download).suggestedFilename()).toMatch(new RegExp(`\\${ext}$`));
	}

	// X-ray: the control without owner or ETA is listed, and the link opens it.
	await page.goto('/xray');
	await page
		.getByRole('region', { name: /Controls without an ETA/ })
		.getByRole('link', { name })
		.click();
	await expect(page).toHaveURL(new RegExp(`/applied-controls/${control.id}$`));

	// French: the whole interface, then back to English for the other flows.
	const switchTo = async (label: string) => {
		await page.getByRole('button', { name: /Account menu|Menu du compte/ }).click();
		await page.getByRole('menuitemradio', { name: label }).click();
	};
	try {
		await switchTo('Français');
		await expect(page.getByRole('link', { name: 'Contrôles qualité' })).toBeVisible();
		await expect(page.getByRole('link', { name: 'Tableau de bord' })).toBeVisible();
	} finally {
		await switchTo('English');
		await expect(page.getByRole('link', { name: 'Quality checks' })).toBeVisible();
	}
});
