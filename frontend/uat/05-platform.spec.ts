/** E. Platform services (F-08). */
import { corp } from './fixtures.ts';
import { ADMIN, RUN, anon, apiAs, demo, evidence, expect, list, login, method, ok, test } from './lib.ts';

test('UAT-PLT-01 Health & build', async () => {
	method('API');
	const a = await anon();
	const health = await a.get('/api/health/');
	expect(health.status()).toBe(200);
	expect(await health.json()).toEqual({ status: 'ok' });
	const api = await apiAs(demo.analyst);
	const build = await ok<Record<string, unknown>>(await api.get('/api/build/'));
	expect(build).toHaveProperty('version');
	expect(build).toHaveProperty('commit');
	evidence(
		`/api/health/ (no login) → ${JSON.stringify(await health.json())}; /api/build/ → ${JSON.stringify(build)}.`
	);
});

test('UAT-PLT-02 Audit log records changes', async ({ page }) => {
	method('UI');
	const admin = await apiAs(ADMIN.email);
	const ctl = (await list(admin, '/api/applied-controls/?search=Central%20logging'))[0];
	await login(page, ADMIN.email);
	await page.goto(`/applied-controls/${ctl?.id}/edit`);
	await page.getByRole('textbox', { name: 'Description' }).fill(`Edited for UAT ${RUN}`);
	await page.getByRole('button', { name: 'Save' }).click();
	await expect(page.getByText(/saved|updated/i).first()).toBeVisible();
	await page.goto('/settings');
	await page.getByRole('link', { name: /Audit log/ }).click();
	await page.getByRole('combobox', { name: 'Filter by User' }).selectOption({ label: ADMIN.email });
	await expect(page).toHaveURL(/actor=/);
	await page.getByRole('combobox', { name: 'Filter by Object' }).selectOption({ label: 'Applied controls' });
	await expect(page).toHaveURL(/model=appliedcontrol/);
	const row = page.getByRole('row', { name: /Central logging/ }).first();
	await expect(row).toContainText(ADMIN.email);
	await expect(row).toContainText('description');
	const text = (await row.textContent())?.replace(/\s+/g, ' ').trim();
	evidence(`Edited "Central logging"; Audit log filtered by actor and object shows: "${text}".`);
});

test('UAT-PLT-03 Audit log admin-only', async ({ page }) => {
	method('UI+API');
	const mgr = await apiAs(demo.manager);
	const res = await mgr.get('/api/audit-log/');
	expect([403, 404]).toContain(res.status());
	await login(page, demo.manager);
	await page.goto('/settings');
	await expect(page.getByRole('link', { name: /Audit log/ })).toHaveCount(0);
	evidence(`Manager: /api/audit-log/ → ${res.status()}; Settings shows no Audit log link.`);
});

test('UAT-PLT-04 Filtering labels', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const name = `pci${RUN}`;
	const made = await ok<{ id: string }>(await api.post('/api/filtering-labels/', { data: { label: name } }));
	const bad = await api.post('/api/filtering-labels/', { data: { label: 'bad label!' } });
	expect(bad.status()).toBe(400);
	const c = await corp(api);
	const ctl = (await list(api, `/api/applied-controls/?folder=${c.id}`))[0];
	await ok(await api.patch(`/api/applied-controls/${ctl?.id}/`, { data: { filtering_labels: [made.id] } }));
	const filtered = await list(api, `/api/applied-controls/?filtering_labels=${made.id}`);
	expect(filtered.map((r) => r.id)).toEqual([ctl?.id]);
	const rename = await api.patch(`/api/filtering-labels/${made.id}/`, { data: { label: 'renamed' } });
	expect(rename.status()).toBe(403);
	evidence(
		`"${name}" created; "bad label!" → ${bad.status()} ${await bad.text()}; attached to "${ctl?.name}", the filter returns only it; rename by the analyst → ${rename.status()}.`
	);
});

test('UAT-PLT-05 Feature flag hides module', async ({ page }) => {
	method('UI+API');
	await login(page, ADMIN.email);
	await page.goto('/settings/feature-flags');
	await page.getByRole('checkbox', { name: 'Risk' }).uncheck();
	await page.getByRole('button', { name: 'Save' }).click();
	await expect(page.getByText('Settings saved.').or(page.getByText(/saved/i)).first()).toBeVisible();
	try {
		await login(page, demo.analyst);
		const items = await page
			.getByRole('navigation', { name: 'Main navigation' })
			.getByRole('link')
			.allTextContents();
		expect(items.map((t) => t.trim())).not.toContain('Risk assessments');
		expect(items.map((t) => t.trim())).not.toContain('Risk scenarios');
		const api = await apiAs(demo.analyst);
		const res = await api.get('/api/risk-assessments/');
		expect(res.status()).toBe(403);
		evidence(
			`Risk off: the analyst's sidebar has no Risk assessments or Risk scenarios; /api/risk-assessments/ → ${res.status()} ${await res.text()}.`
		);
	} finally {
		const admin = await apiAs(ADMIN.email);
		await ok(await admin.patch('/api/settings/feature-flags/', { data: { value: { risk: true } } }));
	}
});

test('UAT-PLT-06 Auto ref_ids', async () => {
	method('API', 'two creates sent at the same time');
	const api = await apiAs(demo.analyst);
	const c = await corp(api);
	const [a, b] = await Promise.all(
		[1, 2].map(async (i) =>
			ok<{ ref_id: string }>(
				await api.post('/api/applied-controls/', { data: { name: `Parallel ${RUN} ${i}`, folder: c.id } })
			)
		)
	);
	const nums = [a.ref_id, b.ref_id].map((r) => Number(r.replace('AC-', ''))).sort((x, y) => x - y);
	expect(a.ref_id).toMatch(/^AC-\d+$/);
	expect(b.ref_id).toMatch(/^AC-\d+$/);
	expect(nums[1]).toBe((nums[0] ?? 0) + 1);
	evidence(`Two parallel creates → ${a.ref_id} and ${b.ref_id}.`);
});
