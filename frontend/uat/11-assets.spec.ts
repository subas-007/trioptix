/** K. Assets (F-17). Stored objective values are 0-4; the display scale (default 1-4) shows them. */
import type { APIRequestContext } from '@playwright/test';
import { corp, pick } from './fixtures.ts';
import { ADMIN, RUN, apiAs, demo, evidence, expect, login, method, ok, test } from './lib.ts';

test.describe.configure({ mode: 'serial' });

let primary = '';
let supporting = '';
const HOUR = 3600;

async function asset(api: APIRequestContext, data: Record<string, unknown>) {
	const c = await corp(api);
	return api.post('/api/assets/', { data: { folder: c.id, type: 'SP', ...data } });
}

const objectives = (c: number, i: number) => ({
	objectives: { confidentiality: { value: c, is_enabled: true }, integrity: { value: i, is_enabled: true } }
});

test('UAT-AST-01 Create primary & supporting', async ({ page }) => {
	method('UI+API', 'C=4, I=3 on the 1-4 display scale = stored 3 and 2');
	const api = await apiAs(demo.analyst);
	const p = await ok<{ id: string; ref_id: string }>(
		await asset(api, { name: `Payroll data ${RUN}`, type: 'PR', security_objectives: objectives(3, 2) })
	);
	const s = await ok<{ id: string; ref_id: string; effective_security_objectives: Record<string, number> }>(
		await asset(api, { name: `DB server ${RUN}`, parent_assets: [p.id] })
	);
	primary = p.id;
	supporting = s.id;
	expect(p.ref_id).toMatch(/^AST-\d+$/);
	expect(s.effective_security_objectives).toMatchObject({ confidentiality: 3, integrity: 2 });
	await login(page, demo.analyst);
	await page.goto(`/assets/${s.id}`);
	await expect(page.getByRole('main')).toContainText('Confidentiality: 4, Integrity: 3');
	await page.goto(`/assets/${s.id}/edit`);
	await expect(page.getByRole('combobox', { name: 'Confidentiality' })).toHaveCount(0);
	const own = await api.patch(`/api/assets/${s.id}/`, { data: { security_objectives: objectives(1, 1) } });
	expect(own.status()).toBe(400);
	evidence(
		`${p.ref_id} primary, ${s.ref_id} supporting child of it. The supporting detail shows "Confidentiality: 4, Integrity: 3" (inherited); its form has no objective fields; setting its own → ${own.status()} ${await own.text()}`
	);
});

test('UAT-AST-02 Primary cannot have parent', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const res = await api.patch(`/api/assets/${primary}/`, { data: { parent_assets: [supporting] } });
	expect(res.status()).toBe(400);
	evidence(`${res.status()} ${await res.text()}`);
});

test('UAT-AST-03 Cycle rejected', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const a = await ok<{ id: string }>(await asset(api, { name: `Chain A ${RUN}` }));
	const b = await ok<{ id: string }>(await asset(api, { name: `Chain B ${RUN}`, parent_assets: [a.id] }));
	const c = await ok<{ id: string }>(await asset(api, { name: `Chain C ${RUN}`, parent_assets: [b.id] }));
	const res = await api.patch(`/api/assets/${a.id}/`, { data: { parent_assets: [c.id] } });
	expect(res.status()).toBe(400);
	expect(await res.text()).toContain('cycle');
	evidence(`A → B → C; making C the parent of A → ${res.status()} ${await res.text()}`);
});

test('UAT-AST-04 DR objectives order', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const dro = (rpo: number, rto: number, mtd?: number) => ({
		disaster_recovery_objectives: {
			objectives: { rpo: { value: rpo }, rto: { value: rto }, ...(mtd ? { mtd: { value: mtd } } : {}) }
		}
	});
	const bad = await api.patch(`/api/assets/${primary}/`, { data: dro(2 * HOUR, HOUR) });
	const good = await api.patch(`/api/assets/${primary}/`, { data: dro(HOUR, 2 * HOUR, 24 * HOUR) });
	expect(bad.status()).toBe(400);
	expect(good.status()).toBe(200);
	evidence(
		`RPO 2 h, RTO 1 h → ${bad.status()} ${await bad.text()}; RPO 1 h, RTO 2 h, MTD 1 d → ${good.status()}.`
	);
});

test('UAT-AST-05 Display scale setting', async ({ page }) => {
	method(
		'UI+API',
		'scale switched to FIPS-199 and back (1-4 is the default, so "change to 1-4" is the starting state)'
	);
	const admin = await apiAs(ADMIN.email);
	const before = await ok<{ value: { security_objective_scale: string } }>(
		await admin.get('/api/settings/global/')
	);
	await login(page, demo.analyst);
	await page.goto(`/assets/${supporting}`);
	const shownBefore = (await page.getByRole('main').textContent()) ?? '';
	await ok(
		await admin.patch('/api/settings/global/', { data: { value: { security_objective_scale: 'FIPS-199' } } })
	);
	try {
		await page.reload();
		await expect(page.getByRole('main')).toContainText('Confidentiality: high, Integrity: moderate');
		const stored = await ok<{ effective_security_objectives: Record<string, number> }>(
			await (await apiAs(demo.analyst)).get(`/api/assets/${supporting}/`)
		);
		expect(stored.effective_security_objectives).toMatchObject({ confidentiality: 3, integrity: 2 });
		evidence(
			`Scale ${before.value.security_objective_scale}: "${shownBefore.match(/Confidentiality: [^,]+, Integrity: \S+/)?.[0]}". FIPS-199: "Confidentiality: high, Integrity: moderate". Stored values unchanged (3, 2).`
		);
	} finally {
		await admin.patch('/api/settings/global/', {
			data: { value: { security_objective_scale: before.value.security_objective_scale } }
		});
	}
});

test('UAT-AST-06 Unique asset name', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	await page.goto('/assets');
	await page
		.getByRole('button', { name: /^Add asset/i })
		.first()
		.click();
	const dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(`payroll DATA ${RUN}`);
	await pick(dialog, 'Domain', 'Corp', 'Demo – Corp IT');
	await dialog.getByRole('combobox', { name: 'Type', exact: true }).selectOption('PR');
	await dialog.getByRole('button', { name: 'Save' }).click();
	const err = dialog.getByText('An asset with this name already exists in this domain.');
	await expect(err).toBeVisible();
	evidence(
		'"payroll DATA" beside "Payroll data" in the same domain → field error "An asset with this name already exists in this domain."'
	);
});
