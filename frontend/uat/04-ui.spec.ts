/** D. Shell & generic UI (F-06, F-07). */
import { readFileSync } from 'node:fs';
import { ra } from './fixtures.ts';
import {
	CLOUD,
	COMPOSE,
	CORP,
	apiAs,
	demo,
	evidence,
	expect,
	feApi,
	list,
	login,
	method,
	sh,
	test
} from './lib.ts';

const nav = (page: import('@playwright/test').Page) =>
	page.getByRole('navigation', { name: 'Main navigation' });

test('UAT-UI-01 Role-aware sidebar', async ({ page }) => {
	method('UI');
	const seen: Record<string, string[]> = {};
	for (const who of ['admin', 'manager', 'analyst', 'auditee', 'reader'] as const) {
		await login(page, demo[who]);
		// Library and Administration fold away: open them to see everything the role may use.
		const closed = nav(page).locator('button[aria-expanded="false"]');
		while (await closed.count()) await closed.first().click();
		seen[who] = (await nav(page).getByRole('link').allTextContents()).map((t) => t.trim()).filter(Boolean);
	}
	expect(seen.admin).toEqual(expect.arrayContaining(['Users', 'Domains', 'Risk matrices']));
	expect(seen.reader).not.toContain('Users');
	expect(seen.reader).not.toContain('User groups');
	const auditeeWork = seen.auditee.filter((t) => !['Help & docs', 'Trioptix'].includes(t));
	expect(auditeeWork).toEqual(['My assignments']);
	// Settings is in the account menu, for every role.
	await page.getByRole('button', { name: /Account menu/ }).click();
	await expect(page.getByRole('menuitem', { name: 'Settings', exact: true })).toBeVisible();
	await page.keyboard.press('Escape');
	for (const who of Object.keys(seen)) evidence(`${who}: ${seen[who].join(' · ')}`);
});

test('UAT-UI-02 Domain switcher persists', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	const switcher = page.getByRole('combobox', { name: 'Domain' });
	await switcher.selectOption({ label: CORP });
	await page.reload();
	await expect(switcher).toHaveValue(
		(await switcher.locator('option', { hasText: CORP }).getAttribute('value')) ?? 'x'
	);
	await page.goto('/applied-controls');
	await expect(page.getByRole('table')).toBeVisible();
	// The Corp IT controls only (the Cloud Platform ones are Endpoint detection and Cloud configuration review).
	await expect(page.getByRole('table')).toContainText('Multi-factor authentication');
	await expect(page.getByRole('table')).not.toContainText('Endpoint detection');
	await expect(page.getByRole('table')).not.toContainText('Cloud configuration review');
	await page.goto('/perimeters');
	await expect(page.getByRole('table')).not.toContainText(CLOUD);
	evidence(
		`Chose ${CORP}; after a reload the switcher still shows it, and Applied controls and Perimeters list only ${CORP}.`
	);
});

test('UAT-UI-03 Theme toggle', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	await page.getByRole('button', { name: /^Theme:/ }).click();
	await page.getByRole('menuitemradio', { name: 'Dark' }).click();
	await expect(page.locator('html')).toHaveClass(/dark/);
	await page.reload();
	await expect(page.locator('html')).toHaveClass(/dark/);
	const color = await page.evaluate(() => getComputedStyle(document.body).color);
	const bg = await page.evaluate(() => getComputedStyle(document.documentElement).backgroundColor);
	await page.getByRole('button', { name: /^Theme:/ }).click();
	await page.getByRole('menuitemradio', { name: 'System' }).click();
	evidence(
		`Dark kept after reload; text ${color} on ${bg} (axe contrast in the dark scheme is part of the E2E a11y suite).`
	);
});

test('UAT-UI-04 Breadcrumbs', async ({ page }) => {
	method('UI');
	const api = await apiAs(demo.analyst);
	const audit = (await list(api, '/api/compliance-assessments/')).find(
		(a) => String(a.folder && (a.folder as { str: string }).str) === CORP
	);
	const gov1 = await ra(api, String(audit?.id), 'GOV-1');
	await login(page, demo.analyst);
	await page.goto(`/requirement-assessments/${gov1.id}`);
	const crumbs = page.getByRole('navigation', { name: 'Breadcrumb' });
	const text = (await crumbs.textContent())?.replace(/\s+/g, ' ').trim();
	await expect(crumbs.getByRole('link')).toHaveText([CORP, String(audit?.name)]);
	await crumbs.getByRole('link', { name: CORP }).click();
	await expect(page.getByRole('heading', { level: 1, name: CORP })).toBeVisible();
	await page.goBack();
	await crumbs.getByRole('link', { name: String(audit?.name) }).click();
	await expect(page.getByRole('heading', { level: 1, name: String(audit?.name) })).toBeVisible();
	evidence(`Breadcrumbs: "${text}"; the domain and audit links open their pages.`);
});

test('UAT-UI-05 Error pages', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	const res = await page.goto('/applied-controls/00000000-0000-0000-0000-000000000000');
	expect(res?.status()).toBe(404);
	const h1 = (await page.getByRole('heading', { level: 1 }).textContent())?.trim();
	await page.getByRole('link', { name: 'Back to home' }).click();
	await expect(page).toHaveURL(/\/analytics/);
	evidence(`HTTP ${res?.status()}, "${h1}", with "Back to home" (→ /analytics).`);
});

test('UAT-UI-06 List search, sort, filter, paginate', async ({ page }) => {
	method('UI+API', 'UI drives the list; the API count with the same query checks it is server-side');
	await login(page, demo.analyst);
	await page.goto('/applied-controls');
	const table = page.getByRole('table');
	const footer = page.getByText(/^\d+–\d+ of \d+$/);
	await page.getByRole('searchbox', { name: /^Search/ }).fill('MFA');
	await expect(page).toHaveURL(/search=MFA/);
	await expect(table).toContainText('Multi-factor authentication');
	await page.getByRole('searchbox', { name: /^Search/ }).fill('');
	await expect(page).not.toHaveURL(/search=/);
	await page.getByRole('button', { name: 'Sort by ETA' }).click();
	await expect(page).toHaveURL(/ordering=eta/);
	await page.getByRole('combobox', { name: 'Filter by Status' }).selectOption('to_do');
	await expect(page).toHaveURL(/status=to_do/);
	const api = await feApi(page, '/applied-controls/?status=to_do&ordering=eta&limit=1');
	const count = ((await api.json()) as { count: number }).count;
	await expect(footer).toHaveText(`1–${count} of ${count}`);
	await expect(table.locator('tbody tr')).toHaveCount(count);
	await page.getByRole('combobox', { name: 'Rows per page' }).selectOption('25');
	await expect(page).toHaveURL(/limit=25/);
	await expect(page).toHaveURL(/status=to_do/);
	const all = ((await (await feApi(page, '/applied-controls/?limit=1')).json()) as { count: number }).count;
	evidence(
		`"MFA" finds Multi-factor authentication; Sort by ETA → ordering=eta; Status = to do → ${count} rows, equal to the API count; Rows per page 25 → limit=25 with the filter kept. (${all} controls visible in all.)`
	);
});

test('UAT-UI-07 CSV export of filtered list', async ({ page }) => {
	method('UI+API');
	await login(page, demo.analyst);
	await page.goto('/applied-controls?status=to_do&ordering=eta');
	const download = page.waitForEvent('download');
	await page.getByRole('link', { name: 'Export CSV' }).click();
	const file = await (await download).path();
	const text = readFileSync(file, 'utf-8');
	const lines = text
		.replace(/^\uFEFF/, '')
		.trim()
		.split(/\r?\n/);
	const api = await feApi(page, '/applied-controls/?status=to_do&limit=500');
	const body = (await api.json()) as { count: number; results: { name: string }[] };
	expect(lines.length - 1).toBe(body.count);
	for (const r of body.results) expect(text).toContain(r.name);
	expect(text.charCodeAt(0)).toBe(0xfeff);
	evidence(
		`CSV: header + ${lines.length - 1} rows = the ${body.count} filtered controls; UTF-8 BOM present.`
	);
});

test('UAT-UI-08 Empty / loading / error / validation states', async ({ page }) => {
	method('UI+shell', 'backend stopped with docker compose stop, then started again');
	test.setTimeout(240_000);
	await login(page, demo.analyst);
	// Empty
	await page.goto('/applied-controls?search=zzz-nothing-matches');
	await expect(page.getByText('Nothing matches these filters.')).toBeVisible();
	await expect(page.getByRole('button', { name: /Clear filters/ })).toBeVisible();
	// Loading: a slow page load shows the skeleton
	await page.goto('/applied-controls');
	await page.route('**/__data.json*', async (route) => {
		await new Promise((r) => setTimeout(r, 1500));
		await route.continue();
	});
	await page.getByRole('combobox', { name: 'Filter by Status' }).selectOption('active');
	await expect(page.locator('[aria-busy="true"]')).toBeVisible();
	await expect(page.getByRole('table')).toBeVisible({ timeout: 10_000 });
	await page.unroute('**/__data.json*');
	// Validation: missing name keeps what was typed
	await page.getByRole('button', { name: 'Add Applied control' }).first().click();
	const dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Description' }).fill('Kept after the error');
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeVisible();
	const errors = (await dialog.getByText(/required|Enter|at least/i).allTextContents()).join(' | ');
	await expect(dialog.getByRole('textbox', { name: 'Description' })).toHaveValue('Kept after the error');
	await dialog.getByRole('button', { name: 'Cancel' }).click();
	// Error with Retry while the backend is down
	sh(`${COMPOSE} stop backend`);
	try {
		const res = await page.goto('/applied-controls');
		expect(res?.status()).toBe(503);
		await expect(page).toHaveURL(/\/applied-controls/);
		await expect(page.getByText('The server could not be reached. Try again.')).toBeVisible();
		await expect(page.getByRole('button', { name: 'Retry' })).toBeVisible();
		const msg = `${res?.status()} ${(await page.getByRole('heading', { level: 1 }).textContent())?.trim()}: The server could not be reached. Try again.`;
		sh(`${COMPOSE} start backend`);
		sh(`${COMPOSE} up -d --wait backend`);
		await page.getByRole('button', { name: 'Retry' }).click();
		await expect(page.getByRole('table')).toBeVisible({ timeout: 20_000 });
		evidence(
			`Empty: "Nothing matches these filters." with Clear filters. Loading: skeleton (aria-busy) while the page loads. Validation: "${errors}", description kept. Backend down: "${msg}" with Retry; Retry after restart shows the list.`
		);
	} finally {
		sh(`${COMPOSE} up -d --wait backend`);
	}
});

test('UAT-UI-09 Translated choice labels', async ({ page }) => {
	method('UI+API');
	await login(page, demo.analyst);
	const choices = (await (await feApi(page, '/applied-controls/status/')).json()) as {
		value: string;
		label: string;
	}[];
	await page.goto('/applied-controls');
	const options = (
		await page.getByRole('combobox', { name: 'Filter by Status' }).locator('option').allTextContents()
	).slice(1);
	expect(options).toEqual(choices.map((c) => c.label));
	await page.getByRole('button', { name: /Account menu/ }).click();
	await page.getByRole('menuitemradio', { name: 'Français' }).click();
	await page.reload();
	await page.getByRole('button', { name: /Account menu|Menu du compte/ }).click();
	await expect(page.getByRole('menuitem', { name: 'Se déconnecter' })).toBeVisible();
	await expect(page.getByText('Langue')).toBeVisible();
	await page.getByRole('menuitemradio', { name: 'English' }).click();
	await page.reload();
	await page.getByRole('button', { name: /Account menu/ }).click();
	await expect(page.getByRole('menuitem', { name: 'Log out' })).toBeVisible();
	evidence(
		`Status options = server choices (${options.join(', ')}). French: "Se déconnecter", "Langue" shown; back to English.`
	);
});
