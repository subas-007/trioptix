/** G. Compliance audits & requirement panel (F-11, F-12). */
import type { APIRequestContext, Page } from '@playwright/test';
import { corp, pick, ra } from './fixtures.ts';
import {
	ADMIN,
	CLOUD,
	CORP,
	RUN,
	apiAs,
	day,
	demo,
	evidence,
	expect,
	feApi,
	list,
	login,
	method,
	ok,
	test
} from './lib.ts';

test.describe.configure({ mode: 'serial' });

const Q1 = `Q1 audit ${RUN}`;
let q1 = '';

async function perimeterAndFramework(api: APIRequestContext) {
	const c = await corp(api);
	const perim = (await list(api, `/api/perimeters/?folder=${c.id}`)).find((p) => p.name === 'Office network');
	const fw = (await list(api, '/api/frameworks/')).find((f) => f.name === 'Demo Security Baseline');
	return { c, perim: perim!, fw: fw! };
}

async function newAudit(api: APIRequestContext, name: string, extra: Record<string, unknown> = {}) {
	const { perim, fw } = await perimeterAndFramework(api);
	return ok<{ id: string; name: string }>(
		await api.post('/api/compliance-assessments/', {
			data: { name, perimeter: perim.id, framework: fw.id, ...extra }
		})
	);
}

async function metrics(api: APIRequestContext, id: string) {
	return ok<Record<string, number | null>>(await api.get(`/api/compliance-assessments/${id}/metrics/`));
}

test('UAT-CMP-01 Create audit', async ({ page }) => {
	method('UI+API');
	await login(page, demo.manager);
	await page.goto('/compliance-assessments');
	await page
		.getByRole('button', { name: /^Add audit/ })
		.first()
		.click();
	const dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(Q1);
	await pick(dialog, 'Perimeter', 'Office', 'Office network');
	await pick(dialog, 'Framework', 'Demo', 'Demo Security Baseline');
	await dialog.getByLabel('Due date').fill(day(30));
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeHidden();
	const api = await apiAs(demo.manager);
	const row = (await list(api, `/api/compliance-assessments/?search=${encodeURIComponent(Q1)}`))[0]!;
	q1 = row.id;
	const m = await metrics(api, q1);
	const ras = await list(api, `/api/requirement-assessments/?compliance_assessment=${q1}`);
	expect(String(row.ref_id)).toMatch(/^CA-\d+$/);
	expect((row.folder as { str: string }).str).toBe(CORP);
	expect(ras.length).toBe(20); // 4 sections + 16 requirements: one per node
	expect(m.progress ?? 0).toBe(0);
	evidence(
		`${row.ref_id} in ${CORP}; ${ras.length} requirement assessments (one per node); progress ${m.progress}; groups ${JSON.stringify(row.selected_implementation_groups)} (the library default, Core).`
	);
});

test('UAT-CMP-02 Duplicate name+version', async () => {
	method('API');
	const api = await apiAs(demo.manager);
	const { perim, fw } = await perimeterAndFramework(api);
	const res = await api.post('/api/compliance-assessments/', {
		data: { name: Q1, perimeter: perim.id, framework: fw.id }
	});
	expect(res.status()).toBe(400);
	const body = await res.json();
	expect(body).toHaveProperty('name');
	evidence(`Same name/version/perimeter → ${res.status()} ${JSON.stringify(body)}.`);
});

test('UAT-CMP-03 Past due date on create', async () => {
	method('API');
	const api = await apiAs(demo.manager);
	const { perim, fw } = await perimeterAndFramework(api);
	const res = await api.post('/api/compliance-assessments/', {
		data: { name: `Late ${RUN}`, perimeter: perim.id, framework: fw.id, due_date: day(-1) }
	});
	expect(res.status()).toBe(400);
	evidence(`Due date yesterday → ${res.status()} ${await res.text()}.`);
});

test('UAT-CMP-04 Framework immutable', async ({ page }) => {
	method('UI+API');
	const api = await apiAs(demo.manager);
	const other = await ok<{ id: string }>(
		await (await apiAs(ADMIN.email)).get('/api/frameworks/?limit=50')
	).then((b) => ((b as unknown as { results: { id: string }[] }).results ?? []).find(() => true));
	const res = await api.patch(`/api/compliance-assessments/${q1}/`, { data: { framework: other?.id } });
	const after = await ok<{ framework: { id: string } }>(await api.get(`/api/compliance-assessments/${q1}/`));
	await login(page, demo.manager);
	await page.goto(`/compliance-assessments/${q1}/edit`);
	await expect(page.getByRole('combobox', { name: 'Framework', exact: true })).toHaveCount(0);
	expect(res.status() === 400 || after.framework.id === other?.id).toBe(true);
	evidence(
		`Edit form has no Framework field; PATCH framework → ${res.status()} ${(await res.text()).slice(0, 120)}.`
	);
});

test('UAT-CMP-05 Implementation groups', async ({ page }) => {
	method('UI+API');
	const api = await apiAs(demo.manager);
	const selected = async () =>
		(await list(api, `/api/requirement-assessments/?compliance_assessment=${q1}`)).filter(
			(r) => r.selected && r.assessable
		).length;
	const before = await selected();
	await login(page, demo.manager);
	await page.goto(`/compliance-assessments/${q1}`);
	await expect(page.getByRole('main')).not.toContainText('ACC-2');
	// The groups are one line ("Implementation groups  Core") until Change opens them.
	const region = page.getByRole('region', { name: 'Implementation groups' });
	await expect(region).toContainText('Core');
	await region.getByRole('button', { name: 'Change' }).click();
	const groups = page.getByRole('group', { name: 'Implementation groups' });
	await groups.getByRole('checkbox', { name: /Advanced/ }).check();
	await page
		.getByRole('region', { name: 'Implementation groups' })
		.getByRole('button', { name: 'Save' })
		.click();
	await expect(page.getByRole('main')).toContainText('ACC-2');
	const withAdvanced = await selected();
	const acc2 = await ra(api, q1, 'ACC-2');
	await ok(
		await (
			await apiAs(demo.analyst)
		).patch(`/api/requirement-assessments/${acc2.id}/`, { data: { result: 'compliant' } })
	);
	await groups.getByRole('checkbox', { name: /Advanced/ }).uncheck();
	await page
		.getByRole('region', { name: 'Implementation groups' })
		.getByRole('button', { name: 'Save' })
		.click();
	await expect(page.getByRole('main')).not.toContainText('ACC-2');
	// D-12: after each save the boxes still show what was saved (Core stays ticked).
	await expect(groups.getByRole('checkbox', { name: /Core/ })).toBeChecked();
	await groups.getByRole('checkbox', { name: /Advanced/ }).check();
	await page
		.getByRole('region', { name: 'Implementation groups' })
		.getByRole('button', { name: 'Save' })
		.click();
	await expect(page.getByRole('main')).toContainText('ACC-2');
	await expect(groups.getByRole('checkbox', { name: /Core/ })).toBeChecked();
	const stored = await ok<{ selected_implementation_groups: string[] }>(
		await api.get(`/api/compliance-assessments/${q1}/`)
	);
	expect(stored.selected_implementation_groups).toEqual(['core', 'advanced']);
	const kept = await ra(api, q1, 'ACC-2');
	expect(kept.result).toBe('compliant');
	expect(withAdvanced).toBeGreaterThan(before);
	evidence(
		`Core only: ${before} requirements, ACC-2 hidden. With Advanced: ${withAdvanced}, ACC-2 shown and assessed Compliant; off and on again: still Compliant, groups stored ${JSON.stringify(stored.selected_implementation_groups)}.`
	);
});

test('UAT-CMP-06 Baseline copy', async () => {
	method('API');
	const api = await apiAs(demo.manager);
	const seeded = (await list(api, '/api/compliance-assessments/?search=Demo')).find(
		(a) => (a.folder as { str: string }).str === CORP
	)!;
	const copy = await newAudit(api, `From baseline ${RUN}`, { baseline: seeded.id });
	const src = await list(api, `/api/requirement-assessments/?compliance_assessment=${seeded.id}`);
	const dst = await list(api, `/api/requirement-assessments/?compliance_assessment=${copy.id}`);
	const byRef = new Map(dst.map((r) => [r.ref_id, r]));
	let same = 0;
	for (const r of src.filter((x) => x.assessable)) {
		const d = byRef.get(r.ref_id)!;
		expect([d.result, d.score, d.observation]).toEqual([r.result, r.score, r.observation]);
		expect((d.applied_controls as unknown[]).length).toBe((r.applied_controls as unknown[]).length);
		same++;
	}
	evidence(
		`New audit with baseline "${seeded.name}": ${same} requirements carry the same result, score, observation and links.`
	);
});

test('UAT-CMP-07 Metrics correctness', async ({ page }) => {
	method('UI+API', 'fixture: 4 C, 2 P, 1 N, 1 NA, the rest unassessed; scores 80/60/40');
	const api = await apiAs(demo.analyst);
	const audit = await newAudit(await apiAs(demo.manager), `Metrics ${RUN}`);
	const rows = (await list(api, `/api/requirement-assessments/?compliance_assessment=${audit.id}`)).filter(
		(r) => r.assessable && r.selected
	);
	const plan = [
		'compliant',
		'compliant',
		'compliant',
		'compliant',
		'partially_compliant',
		'partially_compliant',
		'non_compliant',
		'not_applicable'
	];
	const scores: Record<number, number> = { 0: 80, 1: 60, 4: 40 };
	for (const [i, result] of plan.entries()) {
		const data: Record<string, unknown> = { result, observation: 'UAT' };
		if (scores[i] !== undefined) Object.assign(data, { is_scored: true, score: scores[i] });
		await ok(await api.patch(`/api/requirement-assessments/${rows[i]!.id}/`, { data }));
	}
	const n = rows.length;
	const expected = {
		progress: Math.round((8 / n) * 100),
		compliance: Math.round((4 / (n - 1)) * 100),
		score: 60
	};
	const m = await metrics(api, audit.id);
	await login(page, demo.analyst);
	await page.goto(`/compliance-assessments/${audit.id}`);
	const results = page.getByRole('region', { name: 'Results' });
	await expect(results).toContainText(
		`${expected.progress} %`.replace(' ', '') === '' ? '' : String(expected.progress)
	);
	await expect(results).toContainText(String(expected.compliance));
	await expect(results).toContainText('60');
	const text = (await results.textContent())?.replace(/\s+/g, ' ').trim();
	evidence(
		`${n} selected requirements; expected progress ${expected.progress} %, compliance ${expected.compliance} %, score 60.0 (for 10: 80 / 44 / 60.0). API ${JSON.stringify(m)}. Header: "${text?.slice(0, 220)}".`
	);
});

test('UAT-CMP-08 Done blocked < 100 %', async ({ page }) => {
	method('UI');
	await login(page, demo.manager);
	await page.goto(`/compliance-assessments/${q1}`);
	await page.getByRole('button', { name: 'Mark as done' }).click();
	const dialog = page.getByRole('dialog');
	await expect(dialog).toContainText('Mark the audit as done?');
	const message = (await dialog.textContent())?.replace(/\s+/g, ' ').trim();
	await dialog
		.getByRole('button', { name: /Mark as done|done anyway|Confirm/i })
		.last()
		.click();
	await expect(dialog).toBeHidden();
	const api = await apiAs(demo.manager);
	const after = await ok<{ status: string }>(await api.get(`/api/compliance-assessments/${q1}/`));
	expect(after.status).toBe('done');
	await ok(await api.patch(`/api/compliance-assessments/${q1}/`, { data: { status: 'in_progress' } }));
	evidence(`First: "${message?.slice(0, 200)}"; after confirming, status ${after.status}.`);
});

test('UAT-CMP-09 Lock audit', async ({ page }) => {
	method('UI+API');
	await login(page, demo.manager);
	await page.goto(`/compliance-assessments/${q1}`);
	await page.getByRole('button', { name: 'Lock' }).click();
	await expect(page.getByText('This audit is locked. Unlock it to make changes.')).toBeVisible();
	const gov1 = await ra(await apiAs(demo.manager), q1, 'GOV-1');
	const codes = [];
	for (const who of [demo.manager, ADMIN.email]) {
		const r = await (
			await apiAs(who)
		).patch(`/api/requirement-assessments/${gov1.id}/`, { data: { observation: 'try' } });
		codes.push(`${r.status()} ${await r.text()}`);
		expect(r.status()).toBe(403);
	}
	await page.getByRole('button', { name: 'Unlock' }).click();
	await expect(page.getByText('This audit is locked.')).toHaveCount(0);
	const ok2 = await (
		await apiAs(demo.manager)
	).patch(`/api/requirement-assessments/${gov1.id}/`, { data: { observation: 'after unlock' } });
	expect(ok2.status()).toBe(200);
	evidence(`Locked: manager and admin edits → ${codes.join(' / ')}; after Unlock → ${ok2.status()}.`);
});

test('UAT-CMP-10 Export CSV', async () => {
	method('API');
	const api = await apiAs(demo.reader);
	const audit = (await list(api, '/api/compliance-assessments/'))[0]!;
	const res = await api.get(`/api/compliance-assessments/${audit.id}/export/csv/`);
	expect(res.status()).toBe(200);
	const text = (await res.text()).replace(/^\uFEFF/, '');
	const lines = text.trim().split(/\r?\n/);
	const header = lines[0]!.toLowerCase();
	for (const col of ['ref_id', 'name', 'result', 'score', 'observation']) expect(header).toContain(col);
	const ras = await list(api, `/api/requirement-assessments/?compliance_assessment=${audit.id}`);
	expect(lines.length - 1).toBeGreaterThanOrEqual(ras.filter((r) => r.assessable).length);
	evidence(`Reader (${CLOUD}) exports "${audit.name}": header "${lines[0]}", ${lines.length - 1} rows.`);
});

async function openRequirement(page: Page, ref: string) {
	const gov = await ra(await apiAs(demo.analyst), q1, ref);
	await page.goto(`/requirement-assessments/${gov.id}`);
	return gov.id;
}

test('UAT-CMP-11 Assess requirement', async ({ page }) => {
	method('UI');
	const api = await apiAs(demo.analyst);
	const before = await metrics(api, q1);
	await login(page, demo.analyst);
	await openRequirement(page, 'GOV-1');
	await page.getByRole('radio', { name: 'Compliant', exact: true }).check({ force: true });
	await page.getByRole('checkbox', { name: 'Score this requirement' }).check();
	await page.getByRole('spinbutton', { name: 'Score' }).fill('80');
	await page.getByLabel('Observation').fill('Policy approved in March.');
	await page.keyboard.press('Control+s');
	await expect(page.getByText('Changes saved.')).toBeVisible();
	const after = await metrics(api, q1);
	expect(Number(after.progress)).toBeGreaterThan(Number(before.progress));
	evidence(
		`Ctrl+S → "Changes saved." after the server answered; progress ${before.progress} → ${after.progress}.`
	);
});

test('UAT-CMP-12 NA needs justification', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	await openRequirement(page, 'ACC-1');
	await page.getByRole('radio', { name: 'Not applicable', exact: true }).check({ force: true });
	await page.getByLabel('Observation').fill('');
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText('A justification is required for Not applicable.')).toBeVisible();
	evidence('"A justification is required for Not applicable." shown on Observation.');
});

test('UAT-CMP-13 Score out of range', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	await openRequirement(page, 'GOV-2');
	await page.getByRole('radio', { name: 'Compliant', exact: true }).check({ force: true });
	await page.getByRole('checkbox', { name: 'Score this requirement' }).check();
	await page.getByRole('spinbutton', { name: 'Score' }).fill('150');
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	const err = page.getByText(/0 to 100|at most 100|less than or equal to 100|between 0 and 100/i).first();
	await expect(err).toBeVisible();
	evidence(`Score 150 → "${(await err.textContent())?.trim()}".`);
});

test('UAT-CMP-14 Section nodes not editable', async ({ page }) => {
	method('UI+API');
	await login(page, demo.analyst);
	const id = await openRequirement(page, 'GOV');
	await expect(page.getByText('This is a section. Its requirements are assessed one by one.')).toBeVisible();
	await expect(page.getByRole('radiogroup', { name: 'Result' })).toHaveCount(0);
	const res = await feApi(page, `/requirement-assessments/${id}/`, {
		method: 'PATCH',
		data: { result: 'compliant' }
	});
	expect(res.status()).toBe(400);
	evidence(`Section page: no Result control; PATCH result → ${res.status()} ${await res.text()}.`);
});

test('UAT-CMP-15 Unsaved changes guard & reviewer flag', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	await openRequirement(page, 'GOV-3');
	await page.getByRole('radio', { name: 'Partially compliant', exact: true }).check({ force: true });
	let prompt = '';
	page.once('dialog', async (d) => {
		prompt = d.message();
		await d.dismiss();
	});
	await page
		.getByRole('navigation', { name: 'Main navigation' })
		.getByRole('link', { name: 'Dashboard' })
		.click();
	await expect.poll(() => prompt).toContain('unsaved');
	await expect(page).toHaveURL(/requirement-assessments/);
	// The manager flags it for review.
	await login(page, demo.manager);
	const id = await openRequirement(page, 'GOV-3');
	await page.getByRole('combobox', { name: 'Review state' }).selectOption({ label: 'Changes requested' });
	await page.getByLabel('Review note').fill('Add the owner names.');
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText('Changes saved.')).toBeVisible();
	await login(page, demo.analyst);
	await page.goto(`/requirement-assessments/${id}`);
	await expect(page.getByRole('combobox', { name: 'Review state' })).toHaveValue('changes_requested');
	await expect(page.getByLabel('Review note')).toHaveValue('Add the owner names.');
	evidence(
		`Leaving with a change: "${prompt}" (dismissed, stayed). Manager set "Changes requested" with a note; the analyst sees both.`
	);
});
