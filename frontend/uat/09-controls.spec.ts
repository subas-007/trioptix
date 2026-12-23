/** I. Applied controls & remediation (F-14, F-15). */
import type { APIRequestContext } from '@playwright/test';
import { corp, pick, ra } from './fixtures.ts';
import {
	ADMIN,
	CLOUD,
	CORP,
	RUN,
	apiAs,
	byName,
	day,
	demo,
	evidence,
	expect,
	list,
	login,
	method,
	ok,
	test
} from './lib.ts';

test.describe.configure({ mode: 'serial' });

const MFA = `MFA ${RUN}`;
let mfaId = '';

async function control(api: APIRequestContext, data: Record<string, unknown>) {
	const c = await corp(api);
	return api.post('/api/applied-controls/', { data: { folder: c.id, ...data } });
}

async function newAudit(name: string) {
	const api = await apiAs(demo.manager);
	const c = await corp(api);
	const perim = (await list(api, `/api/perimeters/?folder=${c.id}`)).find(
		(p) => p.name === 'Office network'
	)!;
	const fw = (await list(api, '/api/frameworks/')).find((f) => f.name === 'Demo Security Baseline')!;
	return ok<{ id: string }>(
		await api.post('/api/compliance-assessments/', { data: { name, perimeter: perim.id, framework: fw.id } })
	);
}

test('UAT-CTL-01 Create from reference control', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	await page.goto('/applied-controls');
	await page
		.getByRole('button', { name: /^Add Applied control/ })
		.first()
		.click();
	const dialog = page.locator('section[data-drawer]');
	await pick(dialog, 'Domain', 'Corp', CORP);
	await pick(dialog, 'Reference control', 'Multi', /Multi-factor authentication/);
	const name = dialog.getByRole('textbox', { name: 'Name', exact: true });
	await expect(name).toHaveValue('Multi-factor authentication');
	const category = await dialog.getByRole('combobox', { name: 'Category', exact: true }).inputValue();
	const csf = await dialog.getByRole('combobox', { name: 'CSF function', exact: true }).inputValue();
	expect([category, csf]).toEqual(['technical', 'protect']);
	await name.fill(MFA); // editable: the seeded "Multi-factor authentication" already exists here
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeHidden();
	const row = await byName(await apiAs(demo.analyst), '/api/applied-controls/', MFA);
	mfaId = String(row.id);
	expect(String(row.ref_id)).toMatch(/^AC-\d+$/);
	expect([row.category, row.csf_function]).toEqual(['technical', 'protect']);
	evidence(
		`Picking RC-MFA filled Name "Multi-factor authentication", Category ${category}, CSF ${csf}; name changed to "${MFA}" and saved as ${row.ref_id}.`
	);
});

test('UAT-CTL-02 Validation', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const res = await control(api, {
		name: `Bad ${RUN}`,
		link: 'ftp://x',
		progress_field: 120,
		cost: { build: -5, run: 0 }
	});
	expect(res.status()).toBe(400);
	const body = await res.json();
	for (const f of ['link', 'progress_field', 'cost']) expect(body).toHaveProperty(f);
	evidence(`${res.status()} ${JSON.stringify(body)}`);
});

test('UAT-CTL-03 Quadrant', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const cases: [number | null, string, string | null][] = [
		[4, 'S', 'quick_win'],
		[4, 'L', 'major_project'],
		[2, 'XL', 'questionable'],
		[2, 'S', 'fill_in'],
		[4, '', null]
	];
	const got: string[] = [];
	for (const [i, [impact, effort, want]] of cases.entries()) {
		const c = await ok<{ id: string; quadrant: string | null }>(
			await control(api, { name: `Quadrant ${i} ${RUN}`, control_impact: impact, effort })
		);
		expect(c.quadrant).toBe(want);
		const listed = await list(
			api,
			`/api/applied-controls/?search=${encodeURIComponent(`Quadrant ${i} ${RUN}`)}${want ? `&quadrant=${want}` : ''}`
		);
		// Search splits on spaces ("4" also matches AC-34): count the exact name.
		expect(listed.filter((r) => r.name === `Quadrant ${i} ${RUN}`)).toHaveLength(1);
		got.push(`impact ${impact}, effort ${effort || '—'} → ${c.quadrant ?? 'empty'}`);
	}
	evidence(got.join('; ') + '. The quadrant filter finds each.');
});

test('UAT-CTL-04 Overdue flag', async ({ page }) => {
	method('UI+API');
	const api = await apiAs(demo.analyst);
	const name = `Late ${RUN}`;
	const c = await ok<{ id: string; is_overdue: boolean }>(
		await control(api, { name, eta: day(-1), status: 'to_do' })
	);
	expect(c.is_overdue).toBe(true);
	await login(page, demo.analyst);
	await page.goto(`/applied-controls?search=${encodeURIComponent(name)}`);
	const row = page.getByRole('row').filter({ hasText: name });
	await expect(row).toContainText('overdue');
	const after = await ok<{ is_overdue: boolean }>(
		await api.patch(`/api/applied-controls/${c.id}/`, { data: { status: 'active' } })
	);
	expect(after.is_overdue).toBe(false);
	await page.reload();
	await expect(row).not.toContainText('overdue');
	evidence(
		'ETA yesterday + To do: the list marks the ETA "overdue" (danger colour plus text); after Active the marker is gone.'
	);
});

test('UAT-CTL-05 To-do & duplicate', async ({ page }) => {
	method('UI+API');
	const api = await apiAs(demo.analyst);
	const todo = await ok<Record<string, unknown>>(await api.get('/api/applied-controls/todo/'));
	const overdue = await list(api, '/api/applied-controls/?overdue=true');
	const upcoming = await list(api, '/api/applied-controls/?upcoming=true');
	expect(overdue.length).toBeGreaterThan(0);
	await login(page, demo.analyst);
	await page.goto(`/applied-controls/${mfaId}`);
	await page.getByRole('button', { name: 'Duplicate' }).click();
	await expect(page.getByText('Copy created.')).toBeVisible();
	await expect(page).not.toHaveURL(new RegExp(mfaId));
	const copyId = page.url().split('/').pop()!;
	const copy = await ok<{ ref_id: string; name: string }>(await api.get(`/api/applied-controls/${copyId}/`));
	const orig = await ok<{ ref_id: string }>(await api.get(`/api/applied-controls/${mfaId}/`));
	expect(copy.ref_id).not.toBe(orig.ref_id);
	await page.goto('/applied-controls?overdue=true');
	await expect(page.getByRole('table')).toBeVisible();
	evidence(
		`To-do: ${overdue.length} overdue, ${upcoming.length} due in 30 days (filters "Overdue" / "Due in 30 days"; /todo/ keys ${Object.keys(todo).join(', ')}). Duplicate of ${orig.ref_id} → ${copy.ref_id} "${copy.name}".`
	);
	await api.delete(`/api/applied-controls/${copyId}/`);
});

test('UAT-CTL-06 One control, many requirements', async ({ page }) => {
	method('UI+API');
	const api = await apiAs(demo.analyst);
	const audits = [await newAudit(`Links A ${RUN}`), await newAudit(`Links B ${RUN}`)];
	for (const a of audits) {
		const acc1 = await ra(api, a.id, 'ACC-1');
		await ok(
			await api.patch(`/api/requirement-assessments/${acc1.id}/`, { data: { applied_controls: [mfaId] } })
		);
	}
	const c = await corp(api);
	const scenario = (await list(api, `/api/risk-scenarios/?folder=${c.id}`))[0]!;
	const existing = ((scenario.existing_applied_controls as { id: string }[]) ?? []).map((x) => x.id);
	await ok(
		await api.patch(`/api/risk-scenarios/${scenario.id}/`, {
			data: { existing_applied_controls: [...existing, mfaId] }
		})
	);
	await login(page, demo.analyst);
	await page.goto(`/applied-controls/${mfaId}`);
	const reqs = page.getByRole('region', { name: 'Requirements using this control' });
	const scen = page.getByRole('region', { name: 'Risk scenarios using this control' });
	await expect(reqs.getByRole('row').filter({ hasText: 'ACC-1' })).toHaveCount(2);
	await expect(scen.getByRole('row').filter({ hasText: String(scenario.name) })).toHaveCount(1);
	evidence(
		`Control detail: ACC-1 in "Links A ${RUN}" and "Links B ${RUN}" under "Requirements using this control"; "${scenario.name}" under "Risk scenarios using this control".`
	);
});

test('UAT-CTL-07 Unique name per domain', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const dup = await control(api, { name: MFA.toLowerCase() });
	expect(dup.status()).toBe(400);
	const mgr = await apiAs(ADMIN.email); // the analyst and manager work in Corp IT only
	const cloud = (await list(mgr, '/api/folders/?content_type=DO')).find((f) => f.name === CLOUD)!;
	const other = await mgr.post('/api/applied-controls/', { data: { folder: cloud.id, name: MFA } });
	expect(other.status()).toBe(201);
	evidence(
		`"${MFA.toLowerCase()}" in ${CORP} → ${dup.status()} ${await dup.text()}; "${MFA}" in ${CLOUD} → ${other.status()}.`
	);
	await mgr.delete(`/api/applied-controls/${(await other.json()).id}/`);
});

test('UAT-CTL-08 Gap → control from audit', async ({ page }) => {
	method('UI');
	const audit = await newAudit(`Gap ${RUN}`);
	const api = await apiAs(demo.analyst);
	const acc3 = await ra(api, audit.id, 'GOV-2');
	await login(page, demo.analyst);
	await page.goto(`/requirement-assessments/${acc3.id}`);
	await page.getByRole('radio', { name: 'Non compliant', exact: true }).check({ force: true });
	await page.getByLabel('Observation').fill('No owner named.');
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText('Changes saved.')).toBeVisible();
	await page.getByRole('button', { name: 'Create control from gap' }).click();
	const dialog = page.locator('section[data-drawer]');
	const name = `Name owners ${RUN}`;
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(name);
	await pick(dialog, 'Owners', demo.analyst, demo.analyst);
	await dialog.getByRole('combobox', { name: 'Owners', exact: true }).press('Escape');
	await dialog.getByLabel('ETA').fill(day(14));
	await dialog.getByRole('button', { name: 'Create and link' }).click();
	await expect(page.getByText('Control created and linked.')).toBeVisible();
	const created = await byName(api, '/api/applied-controls/', name);
	const linked = await ok<{ applied_controls: { id: string }[] }>(
		await api.get(`/api/requirement-assessments/${acc3.id}/`)
	);
	expect(created.status).toBe('to_do');
	expect((created.folder as { str: string }).str).toBe(CORP);
	expect(linked.applied_controls.map((x) => x.id)).toContain(created.id);
	evidence(
		`"${name}" ${created.ref_id}: status ${created.status}, domain ${(created.folder as { str: string }).str}, linked to GOV-2.`
	);
});
