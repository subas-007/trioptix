/** The world one E2E run works in: written by global-setup, read by the specs. */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import type { Locator, Page } from '@playwright/test';

export const STATE_FILE = fileURLToPath(new URL('./.state.json', import.meta.url));
export const PASSWORD = 'E2e-Pass-2026!x';

export interface World {
	run: string;
	domain: { id: string; name: string };
	perimeter: { id: string; name: string };
	framework: { id: string; name: string };
	matrix: { id: string; name: string };
	control: { id: string; name: string };
	users: { manager: string; auditee: string; analyst: string; reader: string };
}

export function world(): World {
	return JSON.parse(readFileSync(STATE_FILE, 'utf-8')) as World;
}

export async function login(page: Page, email: string): Promise<void> {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(email);
	await page.getByLabel('Password').fill(PASSWORD);
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

/** Pick `option` in the shared AutocompleteSelect labelled `label`, inside `scope`. */
export async function pick(scope: Page | Locator, label: string, search: string, option: RegExp | string) {
	const box = scope.getByRole('combobox', { name: label, exact: true });
	await box.click();
	await box.fill(search);
	await scope.getByRole('option', { name: option }).first().click();
}
