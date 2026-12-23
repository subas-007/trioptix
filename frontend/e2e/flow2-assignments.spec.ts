/** E2E-2 (Spec §14): audit → assign → submit → request changes → resubmit → close. */
import { expect, test } from '@playwright/test';
import { answer, createAudit } from './helpers.ts';
import { login, pick, world } from './world.ts';

test('an assignment goes through review', async ({ page }) => {
	const w = world();
	const name = `Assigned audit ${w.run}`;
	await login(page, w.users.manager);
	const auditUrl = await createAudit(page, w, name);
	// The audit's own link (the sidebar has a cross-audit "Assignments" item too).
	await page.getByRole('main').getByRole('link', { name: 'Assignments', exact: true }).click();
	await page.waitForURL(/\/assignments$/);
	const assignmentsUrl = page.url();

	await pick(page, 'Assignees', w.users.auditee, w.users.auditee);
	// A multiple select keeps its list open; close it so it does not cover the picker.
	await page.getByRole('combobox', { name: 'Assignees', exact: true }).press('Escape');
	await expect(page.getByRole('listbox', { name: 'Assignees' })).toBeHidden();
	const picker = page.getByRole('group', { name: /Requirements/ });
	await picker.getByRole('checkbox').nth(0).check();
	await picker.getByRole('checkbox').nth(1).check();
	await page.getByRole('button', { name: 'Create assignment' }).click();
	await expect(page.getByText('Assignment created.')).toBeVisible();
	await page.getByRole('button', { name: 'Start', exact: true }).click();
	await expect(page.getByRole('button', { name: 'Back to draft' })).toBeVisible();

	// The auditee lands on its assignments and answers both requirements.
	await login(page, w.users.auditee);
	await expect(page).toHaveURL(/\/my-assignments$/);
	const card = page.getByRole('article').filter({ hasText: name });
	const hrefs = await card
		.locator('li a[href^="/requirement-assessments/"]')
		.evaluateAll((links) => links.map((a) => a.getAttribute('href') ?? ''));
	expect(hrefs).toHaveLength(2);
	await answer(page, hrefs[0]!, 'Compliant');
	await page.goto('/my-assignments');
	// Submitting with a gap is refused and names the requirement still to assess.
	await card.getByRole('button', { name: 'Submit for review' }).click();
	await expect(card.getByRole('alert')).toContainText('Assess these requirements');
	await answer(page, hrefs[1]!, 'Partially compliant');
	await page.goto('/my-assignments');
	await card.getByRole('button', { name: 'Submit for review' }).click();
	await expect(page.getByText('Submitted for review.')).toBeVisible();

	// The manager finds it in the cross-audit list (docs/12, OQ-25), waiting for review, and opens
	// it on its audit.
	await login(page, w.users.manager);
	await page
		.getByRole('navigation', { name: 'Main navigation' })
		.getByRole('link', { name: 'All assignments', exact: true })
		.click();
	await page.waitForURL(/\/requirement-assignments/);
	await page.getByRole('searchbox').fill(name);
	await page.waitForURL(/search=/);
	const row = page.getByRole('row').filter({ hasText: name });
	await expect(row).toHaveCount(1);
	await expect(row).toContainText('Submitted');
	await row.getByRole('link', { name: `Open ${name}` }).click();
	await expect(page).toHaveURL(assignmentsUrl);
	await page.getByRole('button', { name: 'Request changes' }).click();
	const dialog = page.getByRole('dialog');
	await dialog.getByLabel('Notes').fill('Attach the signed policy.');
	await dialog.getByRole('button', { name: 'Request changes' }).click();
	await expect(dialog).toBeHidden();

	// The auditee reads the note and resubmits.
	await login(page, w.users.auditee);
	await expect(card).toContainText('Attach the signed policy.');
	await card.getByRole('button', { name: 'Submit for review' }).click();
	await expect(page.getByText('Submitted for review.')).toBeVisible();

	// The manager closes it; the history shows every step.
	await login(page, w.users.manager);
	await page.goto(assignmentsUrl);
	await page.getByRole('button', { name: 'Close', exact: true }).click();
	const closed = page.getByRole('article');
	await expect(closed.getByText('Closed', { exact: true })).toBeVisible();
	await closed.getByText(/History \(6\)/).click();
	await expect(closed.getByText(/Changes requested · by/)).toBeVisible();
	expect(auditUrl).toContain('/compliance-assessments/');
});
