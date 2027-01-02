/** M. Analytics (F-21). Compared with backend/core/tests/fixtures/analytics_expected.json (pinned by
 * core/tests/test_seed_analytics.py). The demo is reseeded first: earlier areas change its data. */
import { readFileSync } from 'node:fs';
import type { Page } from '@playwright/test';
import {
	COMPOSE,
	CORP,
	apiAs,
	demo,
	evidence,
	expect,
	feApi,
	forget,
	login,
	method,
	ok,
	sh,
	test
} from './lib.ts';

test.describe.configure({ mode: 'serial' });

type Overview = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
const EXPECTED: Record<string, Overview> = JSON.parse(
	readFileSync(new URL('../../backend/core/tests/fixtures/analytics_expected.json', import.meta.url), 'utf8')
);
// Same projection as test_seed_analytics.project().
const DROPPED = new Set([
	'id',
	'today',
	'eta',
	'hexcolor',
	'definition',
	'risk_matrix',
	'risk_assessment',
	'levels_count',
	'description'
]);
function project(v: unknown): unknown {
	if (Array.isArray(v)) return v.map(project);
	if (v && typeof v === 'object')
		return Object.fromEntries(
			Object.entries(v as Record<string, unknown>)
				.filter(([k]) => !DROPPED.has(k))
				.sort(([a], [b]) => (a < b ? -1 : 1))
				.map(([k, x]) => [k, project(x)])
		);
	return v;
}

const TILES: [string, (o: Overview) => number][] = [
	['Overdue controls', (o) => o.controls.overdue.count],
	['Risks above tolerance', (o) => o.risks.high.count],
	['Expired evidence', (o) => o.evidences.expired],
	['Evidence expiring in 30 days', (o) => o.evidences.expiring_30d],
	['My open assignments', (o) => o.assignments.mine.count],
	['Controls due in 30 days', (o) => o.controls.upcoming.count]
];

function tile(page: Page, label: string) {
	return page.getByRole('region', { name: 'Needs attention' }).getByRole('link').filter({ hasText: label });
}

async function tiles(page: Page): Promise<Record<string, number>> {
	const out: Record<string, number> = {};
	for (const [label] of TILES) {
		const text = (await tile(page, label).textContent()) ?? '';
		out[label] = Number(text.replace(label, '').trim());
	}
	return out;
}

async function checkPersona(page: Page, email: string) {
	await login(page, email);
	await page.goto('/analytics');
	const res = await feApi(page, '/analytics/overview/');
	const got = project(await res.json()) as Overview;
	expect(got).toEqual(EXPECTED[email]);
	const shown = await tiles(page);
	for (const [label, pick] of TILES) expect(shown[label], label).toBe(pick(EXPECTED[email]!));
	return shown;
}

test.beforeAll(() => {
	sh(`${COMPOSE} exec -T backend python manage.py seed_demo --reset`);
	for (const u of Object.values(demo)) forget(u); // the demo users were recreated
});

test('UAT-RPT-01 Scoped numbers — analyst', async ({ page }) => {
	method(
		'UI+API',
		'reseeded with seed_demo --reset; the overview the page loads, projected, equals the fixture'
	);
	const shown = await checkPersona(page, demo.analyst);
	evidence(`Analyst: overview = analytics_expected.json["${demo.analyst}"]; tiles ${JSON.stringify(shown)}.`);
});

test('UAT-RPT-02 Scoped numbers — reader', async ({ page }) => {
	method('UI+API');
	const shown = await checkPersona(page, demo.reader);
	const o = EXPECTED[demo.reader]!;
	expect(o.audits.top.map((a: { name: string }) => a.name)).toEqual(['Demo – Cloud audit']);
	evidence(
		`Reader: equals the fixture; only "Demo – Cloud audit" (${o.audits.count} audit); tiles ${JSON.stringify(shown)}.`
	);
});

test('UAT-RPT-03 Drill-down consistency', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	await page.goto('/analytics');
	const n = EXPECTED[demo.analyst]!.controls.overdue.count as number;
	await tile(page, 'Overdue controls').click();
	await expect(page).toHaveURL(/\/applied-controls\?overdue=true/);
	await expect(page.getByRole('table').locator('tbody tr')).toHaveCount(n);
	evidence(`Overdue controls tile (${n}) → /applied-controls?overdue=true with ${n} rows.`);
});

test('UAT-RPT-04 Domain filter', async ({ page }) => {
	method('UI+API');
	await login(page, demo.analyst);
	await page.goto('/analytics');
	const all = await tiles(page);
	const switcher = page.getByRole('combobox', { name: 'Domain' });
	await switcher.selectOption({ label: CORP });
	const id = await switcher.inputValue();
	await expect(page.getByText(`What needs attention in ${CORP}.`, { exact: false })).toBeVisible();
	const scoped = await ok<Overview>(
		await (await apiAs(demo.analyst)).get(`/api/analytics/overview/?folder=${id}`)
	);
	const shown = await tiles(page);
	for (const [label, pick] of TILES) expect(shown[label], label).toBe(pick(scoped));
	expect(scoped.audits.count).toBe(1);
	await switcher.selectOption({ label: 'All domains' });
	evidence(
		`All domains ${JSON.stringify(all)} → ${CORP} ${JSON.stringify(shown)} (= /analytics/overview/?folder=…; audits ${scoped.audits.count}).`
	);
});

test('UAT-RPT-05 Live update', async ({ page }) => {
	method('UI+API');
	await login(page, demo.analyst);
	await page.goto('/analytics');
	const before = (await tiles(page))['Overdue controls']!;
	const api = await apiAs(demo.analyst);
	const overdue = await ok<{ results: { id: string; name: string }[] }>(
		await api.get('/api/applied-controls/?overdue=true')
	);
	const first = overdue.results[0]!;
	await ok(await api.patch(`/api/applied-controls/${first.id}/`, { data: { status: 'active' } }));
	await page.reload();
	await expect(tile(page, 'Overdue controls')).toContainText(String(before - 1));
	evidence(`"${first.name}" set to Active; after a reload Overdue controls ${before} → ${before - 1}.`);
});

test('UAT-RPT-06 High risks list', async ({ page }) => {
	method('UI');
	await login(page, demo.manager);
	await page.goto('/analytics');
	const card = page.getByRole('region', { name: 'Risks above tolerance' });
	const items = card.getByRole('list').first().getByRole('listitem'); // not the By treatment bars
	await expect(items).toHaveCount(3);
	const texts = (await items.allTextContents()).map((t) => t.replace(/\s+/g, ' ').trim());
	expect(texts[0]).toContain('Critical');
	expect(texts.filter((t) => t.includes('High')).length).toBeGreaterThanOrEqual(2);
	evidence(`High risks: ${texts.join(' | ')}.`);
});
