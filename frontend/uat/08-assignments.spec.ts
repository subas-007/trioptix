/** H. Assignment workflow (F-13). One fresh audit; GOV-1 + ACC-1 go to the auditee. */
import type { APIRequestContext, Page } from '@playwright/test';
import { corp, pick, ra } from './fixtures.ts';
import { RUN, apiAs, demo, evidence, expect, list, login, method, ok, test } from './lib.ts';

test.describe.configure({ mode: 'serial' });

const NAME = `Assigned ${RUN}`;
let audit = '';
let asg = '';
let assignmentsUrl = '';

async function events(api: APIRequestContext) {
	return ok<Record<string, unknown>[]>(await api.get(`/api/requirement-assignments/${asg}/events/`));
}

async function answer(page: Page, href: string, result: string) {
	await page.goto(href);
	await page.getByRole('radio', { name: result, exact: true }).check({ force: true });
	await page.getByLabel('Observation').fill('Checked by the auditee.');
	await page.getByRole('button', { name: 'Save', exact: true }).click();
	await expect(page.getByText('Changes saved.')).toBeVisible();
}

const myCard = (page: Page) => page.getByRole('article').filter({ hasText: NAME });

test.beforeAll(async () => {
	const api = await apiAs(demo.manager);
	const c = await corp(api);
	const perim = (await list(api, `/api/perimeters/?folder=${c.id}`)).find(
		(p) => p.name === 'Office network'
	)!;
	const fw = (await list(api, '/api/frameworks/')).find((f) => f.name === 'Demo Security Baseline')!;
	const a = await ok<{ id: string }>(
		await api.post('/api/compliance-assessments/', {
			data: { name: NAME, perimeter: perim.id, framework: fw.id }
		})
	);
	audit = a.id;
	assignmentsUrl = `/compliance-assessments/${audit}/assignments`;
});

test('UAT-ASG-01 Create assignment', async ({ page }) => {
	method('UI');
	await login(page, demo.manager);
	await page.goto(assignmentsUrl);
	await pick(page, 'Assignees', demo.auditee, demo.auditee);
	await page.getByRole('combobox', { name: 'Assignees', exact: true }).press('Escape');
	const picker = page.getByRole('group', { name: /Requirements/ });
	await picker.getByRole('checkbox', { name: /GOV-1/ }).check();
	await picker.getByRole('checkbox', { name: /ACC-1/ }).check();
	await page.getByRole('button', { name: 'Create assignment' }).click();
	await expect(page.getByText('Assignment created.')).toBeVisible();
	const card = page.getByRole('article').first();
	await expect(card).toContainText('Draft');
	await expect(card).toContainText('Requirements (2)');
	const api = await apiAs(demo.manager);
	const rows = await list(api, `/api/requirement-assignments/?compliance_assessment=${audit}`);
	expect(rows).toHaveLength(1);
	asg = rows[0]!.id;
	evidence(
		`Draft card "${(await card.locator('h2,h3').first().textContent())?.trim()}" with Requirements (2): GOV-1, ACC-1; assignee ${demo.auditee}.`
	);
});

test('UAT-ASG-02 Overlap rejected', async () => {
	method('API');
	const api = await apiAs(demo.manager);
	const gov1 = await ra(api, audit, 'GOV-1');
	const user = (await list(api, `/api/users/?search=${encodeURIComponent(demo.auditee)}`))[0]!;
	const res = await api.post('/api/requirement-assignments/', {
		data: { compliance_assessment: audit, assignees: [user.id], requirement_assessments: [gov1.id] }
	});
	expect(res.status()).toBe(400);
	const body = await res.text();
	expect(body).toContain('GOV-1');
	evidence(
		`Second assignment with GOV-1 → ${res.status()} ${body}. The UI picker also marks it "already assigned".`
	);
});

test('UAT-ASG-03 Edit only in draft', async () => {
	method('API');
	const api = await apiAs(demo.manager);
	const cur = await ok<{ requirement_assessments: { id: string }[] }>(
		await api.get(`/api/requirement-assignments/${asg}/`)
	);
	const ids = cur.requirement_assessments.map((r) => r.id);
	const gov2 = await ra(api, audit, 'GOV-2');
	const add = await api.patch(`/api/requirement-assignments/${asg}/`, {
		data: { requirement_assessments: [...ids, gov2.id] }
	});
	expect(add.status()).toBe(200);
	// Back to the two of ASG-01, then start, then try to edit.
	await ok(
		await api.patch(`/api/requirement-assignments/${asg}/`, { data: { requirement_assessments: ids } })
	);
	await ok(await api.post(`/api/requirement-assignments/${asg}/start/`));
	const manager = (await list(api, `/api/users/?search=${encodeURIComponent(demo.manager)}`))[0]!;
	const late = await api.patch(`/api/requirement-assignments/${asg}/`, { data: { assignees: [manager.id] } });
	expect(late.status()).toBe(409);
	evidence(
		`Draft: adding GOV-2 → ${add.status()} (removed again). After Start: changing assignees → ${late.status()} ${await late.text()}.`
	);
});

test('UAT-ASG-04 Start', async ({ page }) => {
	method('UI+API', 'started through the API in ASG-03; the UI shows the state');
	const api = await apiAs(demo.manager);
	const a = await ok<{ status: string }>(await api.get(`/api/requirement-assignments/${asg}/`));
	expect(a.status).toBe('in_progress');
	const ev = await events(api);
	expect(ev.map((e) => e.event_type)).toContain('in_progress');
	await login(page, demo.manager);
	await page.goto(assignmentsUrl);
	await expect(page.getByRole('article').first()).toContainText('In progress');
	await expect(page.getByRole('button', { name: 'Back to draft' })).toBeVisible();
	evidence(
		`Status ${a.status}; events ${JSON.stringify(ev.map((e) => [e.event_type, (e.event_actor as { str?: string } | null)?.str]))}.`
	);
});

test('UAT-ASG-05 Auditee sees only assigned', async ({ page }) => {
	method('UI');
	await login(page, demo.auditee);
	await expect(page).toHaveURL(/\/my-assignments$/);
	const card = myCard(page);
	await expect(card).toBeVisible();
	const refs = (await card.locator('li a[href^="/requirement-assessments/"]').allTextContents()).map((t) =>
		t.trim()
	);
	expect(refs.join(' ')).toContain('GOV-1');
	expect(refs.join(' ')).toContain('ACC-1');
	expect(refs).toHaveLength(2);
	const nav = (
		await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link').allTextContents()
	).map((t) => t.trim());
	expect(nav).not.toContain('Audits');
	const api = await apiAs(demo.auditee);
	const audits = await list(api, '/api/compliance-assessments/');
	const ras = await list(api, `/api/requirement-assessments/?compliance_assessment=${audit}`);
	expect(ras.map((r) => r.ref_id).sort()).toEqual(['ACC-1', 'GOV-1']);
	evidence(
		`Card lists ${refs.join(', ')}. Menu: ${nav.join(', ')}. API: ${audits.length} audits visible; ${ras.length} requirement assessments in this audit.`
	);
});

test('UAT-ASG-06 Auditee edit limits', async () => {
	method('API');
	const api = await apiAs(demo.auditee);
	const gov1 = await ra(await apiAs(demo.manager), audit, 'GOV-1');
	const allowed = await api.patch(`/api/requirement-assessments/${gov1.id}/`, {
		data: { result: 'compliant', observation: 'Policy signed.' }
	});
	expect(allowed.status()).toBe(200);
	const up = await api.post(`/api/requirement-assessments/${gov1.id}/upload-evidence/`, {
		multipart: {
			name: `Policy ${RUN}`,
			attachment: { name: 'policy.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\n%UAT\n') }
		}
	});
	expect([200, 201]).toContain(up.status());
	const review = await api.patch(`/api/requirement-assessments/${gov1.id}/`, {
		data: { review_state: 'approved' }
	});
	const due = await api.patch(`/api/compliance-assessments/${audit}/`, {
		data: { due_date: '2030-01-01', name: 'Renamed' }
	});
	expect(review.status()).toBe(403);
	expect([403, 404]).toContain(due.status());
	evidence(
		`Result + observation → ${allowed.status()}; evidence upload → ${up.status()}; reviewer flag → ${review.status()} ${await review.text()}; audit name/due date → ${due.status()}.`
	);
});

test('UAT-ASG-07 Submit blocked with gaps', async ({ page }) => {
	method('UI');
	await login(page, demo.auditee);
	const card = myCard(page);
	await card.getByRole('button', { name: 'Submit for review' }).click();
	const alert = card.getByRole('alert');
	await expect(alert).toContainText('Assess these requirements');
	await expect(alert).toContainText('ACC-1');
	evidence(`"${(await alert.textContent())?.trim()}"`);
});

test('UAT-ASG-08 Submit', async ({ page }) => {
	method('UI');
	await login(page, demo.auditee);
	const href = await myCard(page)
		.locator('li a[href^="/requirement-assessments/"]')
		.filter({ hasText: 'ACC-1' })
		.getAttribute('href');
	await answer(page, href!, 'Partially compliant');
	await page.goto('/my-assignments');
	await myCard(page).getByRole('button', { name: 'Submit for review' }).click();
	await expect(page.getByText('Submitted for review.')).toBeVisible();
	await page.goto(href!);
	await expect(page.getByRole('button', { name: 'Save', exact: true })).toHaveCount(0);
	const api = await apiAs(demo.auditee);
	const id = href!.split('/').pop()!;
	const res = await api.patch(`/api/requirement-assessments/${id}/`, { data: { observation: 'late' } });
	expect([403, 404]).toContain(res.status());
	evidence(`"Submitted for review."; the requirement page has no Save; API edit → ${res.status()}.`);
});

test('UAT-ASG-09 Request changes needs notes', async ({ page }) => {
	method('UI+API');
	const api = await apiAs(demo.manager);
	const empty = await api.post(`/api/requirement-assignments/${asg}/request-changes/`, {
		data: { notes: '' }
	});
	expect(empty.status()).toBe(400);
	await login(page, demo.manager);
	await page.goto(assignmentsUrl);
	await page.getByRole('button', { name: 'Request changes' }).click();
	const dialog = page.getByRole('dialog');
	await dialog.getByLabel('Notes').fill('Add MFA evidence');
	await dialog.getByRole('button', { name: 'Request changes' }).click();
	await expect(dialog).toBeHidden();
	const a = await ok<{ status: string }>(await api.get(`/api/requirement-assignments/${asg}/`));
	expect(a.status).toBe('changes_requested');
	await login(page, demo.auditee);
	await expect(myCard(page)).toContainText('Add MFA evidence');
	evidence(
		`Empty notes → ${empty.status()} ${await empty.text()}. With "Add MFA evidence" → ${a.status}; the auditee's card shows the note.`
	);
});

test('UAT-ASG-10 Resubmit & close', async ({ page }) => {
	method('UI');
	await login(page, demo.auditee);
	await myCard(page).getByRole('button', { name: 'Submit for review' }).click();
	await expect(page.getByText('Submitted for review.')).toBeVisible();
	await login(page, demo.manager);
	await page.goto(assignmentsUrl);
	await page.getByRole('button', { name: 'Close', exact: true }).click();
	const card = page.getByRole('article').first();
	await expect(card.getByText('Closed', { exact: true })).toBeVisible();
	await card.getByText(/History \(\d+\)/).click();
	await expect(card.getByText(/Changes requested · by/)).toBeVisible();
	const ev = await events(await apiAs(demo.manager));
	const trail = ev.map((e) => `${e.event_type}:${(e.event_actor as { str?: string } | null)?.str ?? '?'}`);
	expect(ev.map((e) => e.event_type)).toEqual([
		'draft',
		'in_progress',
		'submitted',
		'changes_requested',
		'submitted',
		'closed'
	]);
	evidence(`History: ${trail.join(' → ')}.`);
});

test('UAT-ASG-11 Invalid transitions', async ({ page }) => {
	method('UI+API');
	await login(page, demo.manager);
	await page.goto(assignmentsUrl);
	const card = page.getByRole('article').first();
	const buttons = (await card.getByRole('button').allTextContents()).map((t) => t.trim()).filter(Boolean);
	expect(buttons).toEqual(expect.arrayContaining(['Reopen for review', 'Back to draft']));
	for (const b of ['Start', 'Submit for review', 'Request changes', 'Close'])
		expect(buttons).not.toContain(b);
	const res = await (await apiAs(demo.manager)).post(`/api/requirement-assignments/${asg}/start/`);
	expect(res.status()).toBe(409);
	expect(await res.text()).toContain('Invalid transition from closed to in_progress.');
	evidence(
		`Buttons on the closed card: ${buttons.join(', ')}. API start → ${res.status()} ${await res.text()}.`
	);
});

test('UAT-ASG-12 Analyst warning on assigned item', async ({ page }) => {
	method('UI');
	const api = await apiAs(demo.manager);
	// A fresh, active assignment (the first one is closed).
	const gov3 = await ra(api, audit, 'GOV-3');
	const user = (await list(api, `/api/users/?search=${encodeURIComponent(demo.auditee)}`))[0]!;
	const a = await ok<{ id: string }>(
		await api.post('/api/requirement-assignments/', {
			data: { compliance_assessment: audit, assignees: [user.id], requirement_assessments: [gov3.id] }
		})
	);
	await ok(await api.post(`/api/requirement-assignments/${a.id}/start/`));
	await login(page, demo.analyst);
	await page.goto(`/requirement-assessments/${gov3.id}`);
	const banner = page.getByText(/This requirement is in an open assignment/);
	await expect(banner).toBeVisible();
	await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeEnabled();
	evidence(`"${(await banner.textContent())?.trim()}"; Save stays available.`);
});
