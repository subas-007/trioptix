/** FRESH cases (empty database): AUTH-07, AUTH-08, LIB-01, ONB-01. Everything later uses what these leave. */
import { ADMIN, anon, apiAs, evidence, expect, login, method, ok, test } from './lib.ts';

test.describe.configure({ mode: 'serial' });

test('UAT-AUTH-07 First-run creates admin', async ({ page }) => {
	method('UI');
	await page.goto('/');
	await expect(page).toHaveURL(/\/login/);
	await page.getByRole('link', { name: /Set up this instance/i }).click();
	await expect(page).toHaveURL(/\/first-run/);
	await page.getByLabel('Email').fill(ADMIN.email);
	await page.getByLabel('Password').fill(ADMIN.password);
	await page.getByRole('button', { name: /Create|Continue/ }).click();
	await expect(page).toHaveURL(/first-run\?step=2/);
	await expect(page.getByText('Step 2 of 3')).toBeVisible();
	evidence('Admin created and signed in; the wizard moved to step 2 (domain and perimeter).');
});

test('UAT-ONB-01 First-run wizard (domain + perimeter step)', async ({ page }) => {
	method('UI', 'step 2 here; step 3 (demo data) runs after LIB-01');
	await login(page, ADMIN.email);
	await page.goto('/first-run?step=2');
	await page.getByLabel('Domain name').fill('Acme');
	await page.getByLabel('Perimeter name').fill('Head office');
	await page.getByRole('button', { name: 'Continue' }).click();
	await expect(page).toHaveURL(/first-run\?step=3/);
	await expect(page.getByRole('button', { name: 'Load demo data' })).toBeVisible();
	evidence('Domain "Acme" and perimeter "Head office" created; step 3 offers "Load demo data".');
});

test('UAT-AUTH-08 First-run locked forever', async ({ page }) => {
	method('UI+API');
	await page.context().clearCookies();
	await page.goto('/first-run');
	await expect(page.getByText('This instance already has an administrator.')).toBeVisible();
	const a = await anon();
	const res = await a.post('/api/iam/first-run/', {
		data: { email: 'x@uat.test', password: 'Another-Pass-2026!' }
	});
	expect(res.status()).toBe(403);
	evidence(`/first-run shows "already has an administrator"; POST /api/iam/first-run/ → ${res.status()}.`);
});

test('UAT-LIB-01 Load demo library', async ({ page }) => {
	method('UI');
	await login(page, ADMIN.email);
	await page.goto('/libraries');
	const row = page.getByRole('row', { name: /Demo Security Baseline/ });
	await expect(row).toContainText('Built-in');
	await expect(row).toContainText('No');
	await row.getByRole('button', { name: /^Load / }).click();
	await expect(page.getByText(/Demo Security Baseline.* loaded\./)).toBeVisible({ timeout: 30_000 });
	await expect(row).toContainText('Yes');
	const api = await apiAs(ADMIN.email);
	const fw = (await ok<{ results: { id: string }[] }>(await api.get('/api/frameworks/'))).results[0];
	const reqs = (
		await ok<{ count: number }>(
			await api.get(`/api/requirement-nodes/?assessable=true&framework=${fw?.id}&limit=1`)
		)
	).count;
	const rc = (await ok<{ count: number }>(await api.get('/api/reference-controls/?limit=1'))).count;
	const th = (await ok<{ count: number }>(await api.get('/api/threats/?limit=1'))).count;
	const mx = (await ok<{ count: number }>(await api.get('/api/risk-matrices/?limit=1'))).count;
	expect([reqs, rc, th, mx]).toEqual([16, 10, 6, 1]);
	await expect(row).toContainText('Requirements 16 · Controls 10 · Threats 6 · Matrices 1');
	evidence(
		`Loaded from the Libraries page. Objects: ${reqs} requirements, ${rc} reference controls, ${th} threats, ${mx} matrix.`
	);
});

test('UAT-ONB-01 First-run wizard (demo data step)', async ({ page }) => {
	method('UI');
	test.setTimeout(150_000);
	await login(page, ADMIN.email);
	await page.goto('/first-run?step=3');
	await page.getByRole('button', { name: 'Load demo data' }).click();
	await page.waitForURL(/\/analytics/, { timeout: 120_000 });
	await expect(page.getByRole('heading', { name: 'Needs attention' })).toBeVisible();
	await expect(page.getByText(/Next step/i).first()).toBeVisible();
	evidence('Landed on Analytics with the demo numbers and a "Next step" card.');
});
