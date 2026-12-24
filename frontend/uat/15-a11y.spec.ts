/** P. Accessibility & responsive (F-24). A11Y-02 needs a screen reader and a person. */
import type { Page } from '@playwright/test';
import { CORP, apiAs, demo, evidence, expect, list, login, method, test } from './lib.ts';

test.describe.configure({ mode: 'serial' });

/** What the focused element is called: its label, text or value. */
function focused(page: Page) {
	return page.evaluate(() => {
		const el = document.activeElement as HTMLElement | null;
		if (!el) return { name: '', tag: '', visible: false, inDialog: false, inDrawer: false };
		const style = getComputedStyle(el);
		const ring = style.outlineStyle !== 'none' && style.outlineWidth !== '0px';
		const shadow = style.boxShadow !== 'none';
		return {
			name: (
				el.getAttribute('aria-label') ??
				((el as HTMLInputElement).labels?.[0]?.textContent || null) ??
				el.textContent ??
				''
			)
				.replace(/\s+/g, ' ')
				.trim(),
			tag: el.tagName.toLowerCase(),
			visible: el.matches(':focus-visible') && (ring || shadow),
			inDialog: Boolean(el.closest('[role="dialog"]')),
			inDrawer: Boolean(el.closest('section[data-drawer]'))
		};
	});
}

/** Press Tab until the focused element's name matches, as a keyboard user would. */
async function tabTo(page: Page, name: RegExp, max = 80) {
	for (let i = 0; i < max; i++) {
		await page.keyboard.press('Tab');
		const f = await focused(page);
		if (name.test(f.name)) {
			expect(f.visible, `focus ring on "${f.name}"`).toBe(true);
			return i + 1;
		}
	}
	throw new Error(`Tab never reached ${name}`);
}

test('UAT-A11Y-01 Keyboard-only audit flow', async ({ page }) => {
	method('UI (keyboard only after sign-in)');
	const api = await apiAs(demo.analyst);
	const audit = (await list(api, '/api/compliance-assessments/?search=Baseline')).find(
		(a) => (a.folder as { str: string }).str === CORP
	)!;
	await login(page, demo.analyst);
	await page.goto('/analytics');
	const steps: string[] = [];
	await page.keyboard.press('Tab');
	expect((await focused(page)).name).toBe('Skip to content');
	await page.keyboard.press('Enter');
	steps.push('Tab → "Skip to content", Enter');
	steps.push(`${await tabTo(page, /^Audits$/)} Tab → Audits (sidebar)`);
	await page.keyboard.press('Enter');
	await page.waitForURL(/\/compliance-assessments$/);
	steps.push(`${await tabTo(page, new RegExp(`^View ${audit.name}$`))} Tab → View ${audit.name}`);
	await page.keyboard.press('Enter');
	await page.waitForURL(/\/compliance-assessments\/[0-9a-f-]+$/);
	steps.push(`${await tabTo(page, /GOV-4/)} Tab → GOV-4 in the tree`);
	await page.keyboard.press('Enter');
	await page.waitForURL(/\/requirement-assessments\//);
	steps.push(
		`${await tabTo(page, /^(Compliant|Not assessed|Partially compliant|Non compliant|Not applicable)$/)} Tab → Result`
	);
	// Arrows move within the radio group until Non compliant.
	for (let i = 0; i < 6 && (await focused(page)).name !== 'Non compliant'; i++)
		await page.keyboard.press('ArrowRight');
	expect((await focused(page)).name).toBe('Non compliant');
	await page.keyboard.press('Control+s');
	await expect(page.getByText('Changes saved.')).toBeVisible();
	steps.push('ArrowRight → Non compliant, Ctrl+S → "Changes saved."');
	steps.push(`${await tabTo(page, /^Create control from gap$/)} Tab → Create control from gap`);
	await page.keyboard.press('Enter');
	// Release 2: the form opens inline under the page (no dialog), with focus on its first field.
	const drawer = page.locator('section[data-drawer]');
	await expect(drawer).toBeVisible();
	await expect(page.getByRole('dialog')).toHaveCount(0);
	expect((await focused(page)).inDrawer, 'focus moves into the inline form').toBe(true);
	for (let i = 0; i < 3; i++) {
		await page.keyboard.press('Tab');
		expect((await focused(page)).inDrawer, `Tab ${i + 1} walks the form's fields`).toBe(true);
	}
	// Esc closes the innermost layer first: an open option list (combobox pattern), then the form.
	let presses = 0;
	while ((await drawer.count()) > 0 && presses < 3) {
		await page.keyboard.press('Escape');
		presses++;
		await page.waitForTimeout(400);
	}
	await expect(drawer).toBeHidden();
	expect((await focused(page)).name).toBe('Create control from gap');
	steps.push(
		`the form opens inline with focus on its first field; Tab walks its fields; Esc (${presses}×: an open option list first) closes it and focus returns to its button`
	);
	evidence(steps.join('; ') + '. A focus ring was visible at every stop.');
});

test('UAT-A11Y-02 Screen reader labels', async () => {
	method('manual', 'NVDA or VoiceOver, by a person');
	test.skip(
		true,
		'Manual: needs a screen reader. Automated proxies: axe in E2E flow 7 and label checks across this suite.'
	);
});

test('UAT-A11Y-03 Color not sole signal', async ({ page }) => {
	method('UI', 'page rendered with a grayscale filter');
	const api = await apiAs(demo.manager);
	const ra = (await list(api, '/api/risk-assessments/'))[0]!;
	await login(page, demo.manager);
	await page.goto(`/risk-assessments/${ra.id}`);
	await page.addStyleTag({ content: 'html { filter: grayscale(1) !important; }' });
	const cells = page
		.getByRole('region', { name: /^Current level: scenarios per probability and impact/ })
		.getByRole('button');
	const texts = (await cells.allTextContents()).map((t) => t.replace(/\s+/g, ' ').trim());
	expect(texts.length).toBeGreaterThan(0);
	for (const t of texts) expect(t).toMatch(/\d+ (Low|Medium|High|Critical)/);
	const chips = (
		await page
			.getByRole('region', { name: 'Risk scenarios', exact: true })
			.getByRole('table')
			.locator('tbody tr')
			.allTextContents()
	).join(' ');
	expect(chips).toMatch(/Low|Medium|High|Critical/);
	await test.info().attach('heatmap-grayscale', {
		body: await page.screenshot({ fullPage: true }),
		contentType: 'image/png'
	});
	evidence(
		`In grayscale every heatmap cell reads as text (${texts.join(', ')}); the scenario rows name their levels. Screenshot attached.`
	);
});

test('UAT-A11Y-04 Responsive', async ({ page }) => {
	method('UI', 'viewports 360, 768 and 1280 px wide');
	const api = await apiAs(demo.analyst);
	const audit = (await list(api, '/api/compliance-assessments/?search=Baseline'))[0]!;
	await login(page, demo.analyst);
	const out: string[] = [];
	for (const width of [360, 768, 1280]) {
		await page.setViewportSize({ width, height: 900 });
		for (const path of ['/analytics', '/applied-controls', `/compliance-assessments/${audit.id}`]) {
			await page.goto(path);
			await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
			const overflow = await page.evaluate(
				() => document.documentElement.scrollWidth - document.documentElement.clientWidth
			);
			expect(overflow, `${path} at ${width}px`).toBeLessThanOrEqual(0);
		}
		const menu = page.getByRole('button', { name: 'Open navigation' });
		if (width < 1024) {
			await expect(menu).toBeVisible();
			await menu.click();
			await expect(page.getByRole('dialog')).toBeVisible();
			await page.keyboard.press('Escape');
			out.push(`${width}px: no overflow; sidebar in a drawer (Open navigation)`);
		} else {
			await expect(menu).toBeHidden();
			await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeVisible();
			out.push(`${width}px: no overflow; fixed sidebar`);
		}
	}
	evidence(out.join('; ') + '. Pages: dashboard, applied controls list, audit detail.');
});
