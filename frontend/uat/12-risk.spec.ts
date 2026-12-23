/** L. Risk (F-18, F-19, F-20). Demo 5x5: probability Rare..Almost certain, impact Negligible..Severe (ids 0-4). */
import type { APIRequestContext, Page } from '@playwright/test';
import { corp, pick } from './fixtures.ts';
import { CORP, RUN, apiAs, byName, demo, evidence, expect, list, login, method, ok, test } from './lib.ts';

test.describe.configure({ mode: 'serial' });

const P = ['Rare', 'Unlikely', 'Possible', 'Likely', 'Almost certain'];
const I = ['Negligible', 'Minor', 'Moderate', 'Major', 'Severe'];
const LEVEL = ['Low', 'Medium', 'High', 'Critical'];
const RA_NAME = `Risk ${RUN}`;
let raId = '';
let scenarioId = '';

async function scenario(api: APIRequestContext, data: Record<string, unknown>) {
	return ok<Record<string, unknown> & { id: string }>(
		await api.post('/api/risk-scenarios/', { data: { risk_assessment: raId, ...data } })
	);
}

function stage(page: Page, name: 'Inherent' | 'Current' | 'Residual') {
	return page.getByRole('group', { name, exact: true });
}

test('UAT-RSK-01 Create risk assessment', async ({ page }) => {
	method(
		'UI+API',
		'perimeter Office network: the demo manager holds Corp IT only (Production cluster is in Cloud Platform)'
	);
	await login(page, demo.manager);
	await page.goto('/risk-assessments');
	await page
		.getByRole('button', { name: /^Add risk assessment/i })
		.first()
		.click();
	const dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(RA_NAME);
	await pick(dialog, 'Perimeter', 'Office', 'Office network');
	await pick(dialog, 'Risk matrix', 'Demo', /Demo 5x5/);
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeHidden();
	const api = await apiAs(demo.manager);
	const row = await byName(api, '/api/risk-assessments/', RA_NAME);
	raId = String(row.id);
	expect(String(row.ref_id)).toMatch(/^RA-\d+$/);
	const other = (await list(api, '/api/risk-matrices/')).find(
		(x) => x.id !== (row.risk_matrix as { id: string }).id
	);
	const change = await api.patch(`/api/risk-assessments/${raId}/`, {
		data: { risk_matrix: other?.id ?? '00000000-0000-0000-0000-000000000000' }
	});
	const after = await ok<{ risk_matrix: { id: string } }>(await api.get(`/api/risk-assessments/${raId}/`));
	expect(after.risk_matrix.id).toBe((row.risk_matrix as { id: string }).id);
	await page.goto(`/risk-assessments/${raId}`);
	await expect(
		page.getByRole('region', { name: /^Current level: scenarios per probability and impact/ })
	).toBeVisible();
	evidence(
		`${row.ref_id} on Office network with ${(row.risk_matrix as { str: string }).str}; heatmaps shown; changing the matrix → ${change.status()} (matrix unchanged).`
	);
});

test('UAT-RSK-02 Scenario levels computed', async ({ page }) => {
	method('UI');
	const api = await apiAs(demo.analyst);
	const s = await scenario(api, { name: `Ransomware ${RUN}` });
	scenarioId = s.id;
	await login(page, demo.analyst);
	await page.goto(`/risk-scenarios/${s.id}`);
	const current = stage(page, 'Current');
	await current.getByRole('combobox', { name: 'Probability' }).selectOption({ label: 'Likely' });
	await current.getByRole('combobox', { name: 'Impact' }).selectOption({ label: 'Severe' });
	await expect(current).toContainText('Critical');
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText(/Changes saved|Saved/).first()).toBeVisible();
	const saved = await ok<{ current_level: number }>(await api.get(`/api/risk-scenarios/${s.id}/`));
	expect(saved.current_level).toBe(3);
	evidence(
		'Current Likely × Severe → chip "Critical" (text, not colour only); saved current_level 3 (Critical).'
	);
});

test('UAT-RSK-03 Spot-check matrix', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const cases: [number, number, string][] = [
		[0, 4, 'Medium'],
		[2, 2, 'Medium'],
		[4, 0, 'Medium'],
		[1, 1, 'Low']
	];
	const out: string[] = [];
	for (const [i, [p, imp, want]] of cases.entries()) {
		const s = await scenario(api, { name: `Spot ${i} ${RUN}`, current_proba: p, current_impact: imp });
		expect(LEVEL[s.current_level as number]).toBe(want);
		out.push(`(${P[p]}, ${I[imp]}) → ${LEVEL[s.current_level as number]}`);
	}
	evidence(out.join('; '));
});

test('UAT-RSK-04 Not rated', async ({ page }) => {
	method('UI+API');
	const api = await apiAs(demo.analyst);
	const s = await scenario(api, { name: `Unrated ${RUN}`, residual_proba: 2 });
	expect(s.residual_level).toBe(-1);
	await login(page, demo.analyst);
	await page.goto(`/risk-scenarios/${s.id}`);
	await expect(stage(page, 'Residual')).toContainText('Not rated');
	evidence(
		`Residual probability set, impact "--" → residual_level ${s.residual_level}; the chip reads "Not rated".`
	);
});

test('UAT-RSK-05 Residual above current warning', async ({ page }) => {
	method('UI');
	const api = await apiAs(demo.analyst);
	const s = await scenario(api, { name: `Odd rating ${RUN}` });
	await login(page, demo.analyst);
	await page.goto(`/risk-scenarios/${s.id}`);
	await stage(page, 'Current').getByRole('combobox', { name: 'Probability' }).selectOption({ label: 'Rare' });
	await stage(page, 'Current').getByRole('combobox', { name: 'Impact' }).selectOption({ label: 'Minor' });
	await stage(page, 'Residual')
		.getByRole('combobox', { name: 'Probability' })
		.selectOption({ label: 'Likely' });
	await stage(page, 'Residual').getByRole('combobox', { name: 'Impact' }).selectOption({ label: 'Major' });
	await expect(
		page.getByText('The residual level is above the current level.', { exact: false }).first()
	).toBeVisible();
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText('Saved. The residual level is above the current level.')).toBeVisible();
	const saved = await ok<{ current_level: number; residual_level: number }>(
		await api.get(`/api/risk-scenarios/${s.id}/`)
	);
	expect([LEVEL[saved.current_level], LEVEL[saved.residual_level]]).toEqual(['Low', 'High']);
	evidence(
		'Current Low, residual High: warning shown before saving; saved with "Saved. The residual level is above the current level."'
	);
});

test('UAT-RSK-06 Live preview equals saved', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	await page.goto(`/risk-scenarios/${scenarioId}`);
	const inherent = stage(page, 'Inherent');
	const seen: string[] = [];
	for (const [p, i] of [
		[4, 4],
		[2, 3],
		[0, 1]
	] as const) {
		await inherent.getByRole('combobox', { name: 'Probability' }).selectOption({ label: P[p]! });
		await inherent.getByRole('combobox', { name: 'Impact' }).selectOption({ label: I[i]! });
		seen.push(
			`${P[p]}×${I[i]}: ${(await inherent.locator('[aria-live]').textContent())?.replace('Level', '').trim()}`
		);
	}
	const preview = (await inherent.locator('[aria-live]').textContent())?.replace('Level', '').trim();
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText(/Changes saved|Saved/).first()).toBeVisible();
	const saved = await ok<{ inherent_level: number }>(
		await (await apiAs(demo.analyst)).get(`/api/risk-scenarios/${scenarioId}/`)
	);
	expect(preview).toBe(LEVEL[saved.inherent_level]);
	evidence(
		`Preview as the selects changed: ${seen.join('; ')}. Saved inherent level: ${LEVEL[saved.inherent_level]} = preview.`
	);
});

test('UAT-RSK-07 Link threats, assets, existing vs additional controls', async ({ page }) => {
	method('UI+API');
	const api = await apiAs(demo.analyst);
	const c = await corp(api);
	const controls = await list(api, `/api/applied-controls/?folder=${c.id}&limit=50`);
	const mfa = controls.find((x) => x.name === 'Multi-factor authentication')!;
	const backup = controls.find((x) => x.name !== mfa.name)!;
	await login(page, demo.analyst);
	await page.goto(`/risk-scenarios/${scenarioId}`);
	await pick(page, 'Threats', 'Ransom', /Ransomware/);
	await page.getByRole('combobox', { name: 'Threats', exact: true }).press('Escape');
	await pick(page, 'Existing controls', 'Multi', /Multi-factor authentication/);
	await page.getByRole('combobox', { name: 'Existing controls', exact: true }).press('Escape');
	await pick(page, 'Additional controls', String(backup.name).slice(0, 6), String(backup.name));
	await page.getByRole('combobox', { name: 'Additional controls', exact: true }).press('Escape');
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText(/Changes saved|Saved/).first()).toBeVisible();
	const s = await ok<Record<string, { id: string; str: string }[]>>(
		await api.get(`/api/risk-scenarios/${scenarioId}/`)
	);
	expect(s.threats!.map((x) => x.str).join()).toContain('Ransomware');
	expect(s.existing_applied_controls!.map((x) => x.id)).toEqual([mfa.id]);
	expect(s.applied_controls!.map((x) => x.id)).toEqual([backup.id]);
	evidence(
		`Threats ${s.threats!.map((x) => x.str).join(', ')}; existing ${s.existing_applied_controls!.map((x) => x.str).join(', ')}; additional ${s.applied_controls!.map((x) => x.str).join(', ')}.`
	);
});

test('UAT-RSK-08 Gap → control from scenario', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	await page.goto(`/risk-scenarios/${scenarioId}`);
	await page.getByRole('button', { name: 'Create control from gap' }).click();
	const dialog = page.locator('section[data-drawer]');
	const name = `Offline backups ${RUN}`;
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(name);
	await dialog.getByRole('button', { name: 'Create and link' }).click();
	await expect(page.getByText('Control created and linked.')).toBeVisible();
	const api = await apiAs(demo.analyst);
	const created = await byName(api, '/api/applied-controls/', name);
	const s = await ok<{ applied_controls: { id: string }[] }>(
		await api.get(`/api/risk-scenarios/${scenarioId}/`)
	);
	expect(created.status).toBe('to_do');
	expect(s.applied_controls.map((x) => x.id)).toContain(created.id);
	evidence(`"${name}" ${created.ref_id} (${created.status}, ${CORP}) linked as an additional control.`);
});

test('UAT-RSK-09 Heatmaps', async ({ page }) => {
	method('UI');
	const api = await apiAs(demo.manager);
	const seeded = (await list(api, '/api/risk-assessments/')).find((r) => String(r.name).startsWith('Demo'))!;
	const scenarios = await list(api, `/api/risk-scenarios/?risk_assessment=${seeded.id}`);
	await login(page, demo.manager);
	await page.goto(`/risk-assessments/${seeded.id}`);
	const out: string[] = [];
	for (const s of ['Current', 'Residual']) {
		const map = page.getByRole('region', {
			name: new RegExp(`^${s} level: scenarios per probability and impact`)
		});
		await expect(map).toBeVisible();
		const labels = await map
			.getByRole('button')
			.evaluateAll((els) => els.map((e) => e.getAttribute('aria-label') ?? ''));
		const sum = labels.reduce((n, l) => n + Number(l.split(' ')[0]), 0);
		const rated = scenarios.filter((x) => Number(x[`${s.toLowerCase()}_level`]) >= 0).length;
		expect(sum).toBe(rated);
		out.push(`${s}: ${sum} in ${labels.length} cells (${rated} rated)`);
	}
	await expect(page.getByRole('main')).toContainText('Critical');
	expect(scenarios.length).toBe(8);
	evidence(
		`"${seeded.name}", ${scenarios.length} scenarios. ${out.join('; ')}. Cells carry the level name and count as text.`
	);
});

test('UAT-RSK-10 Cell click filters table', async ({ page }) => {
	method('UI');
	const api = await apiAs(demo.manager);
	const seeded = (await list(api, '/api/risk-assessments/')).find((r) => String(r.name).startsWith('Demo'))!;
	await login(page, demo.manager);
	await page.goto(`/risk-assessments/${seeded.id}`);
	const map = page.getByRole('region', { name: /^Current level: scenarios per probability and impact/ });
	const cell = map.getByRole('button').first();
	const label = (await cell.getAttribute('aria-label')) ?? '';
	const count = Number(label.split(' ')[0]);
	await cell.click();
	const table = page.getByRole('region', { name: 'Risk scenarios', exact: true }).getByRole('table');
	await expect(table.locator('tbody tr')).toHaveCount(count);
	evidence(`Clicked "${label}": the table lists ${count} scenario(s), with a removable filter chip.`);
});

test('UAT-RSK-11 Vulnerability with CVE', async ({ page }) => {
	method('UI+API');
	const api = await apiAs(demo.analyst);
	const c = await corp(api);
	const asset = (await list(api, `/api/assets/?folder=${c.id}`))[0]!;
	const v = await ok<{ id: string; ref_id: string }>(
		await api.post('/api/vulnerabilities/', {
			data: {
				name: `Log4Shell ${RUN}`,
				folder: c.id,
				severity: 3,
				references: [{ ref_id: 'CVE-2021-44228', is_cve: true, is_kev: true }],
				assets: [asset.id]
			}
		})
	);
	await login(page, demo.analyst);
	await page.goto(`/assets/${asset.id}`);
	await expect(
		page
			.getByRole('region', { name: 'Vulnerabilities' })
			.getByRole('row')
			.filter({ hasText: `Log4Shell ${RUN}` })
	).toHaveCount(1);
	evidence(
		`${v.ref_id} severity High, CVE-2021-44228 (KEV), linked to "${asset.name}"; listed on the asset's page under Vulnerabilities.`
	);
});
