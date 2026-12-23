import { chromium } from '@playwright/test';
const [out, B, pw] = process.argv.slice(2);
const browser = await chromium.launch();
async function session(email, opts = {}) {
  const ctx = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1440, height: 900 }, ...opts });
  const p = await ctx.newPage();
  await p.goto(B + '/login'); await p.getByLabel('Email').fill(email); await p.getByLabel('Password').fill(pw);
  await p.getByRole('button', { name: 'Sign in' }).click(); await p.waitForURL((u) => !u.pathname.startsWith('/login')); await p.waitForLoadState('networkidle');
  return p;
}
const a = await session('admin@demo.local');
await a.goto(B + '/analytics'); await a.waitForLoadState('networkidle'); await a.screenshot({ path: `${out}/01-dashboard.png` });
await a.goto(B + '/users'); await a.waitForLoadState('networkidle'); await a.screenshot({ path: `${out}/02-users.png` });
await a.getByRole('button', { name: 'Collapse menu' }).click(); await a.goto(B + '/applied-controls'); await a.waitForLoadState('networkidle'); await a.screenshot({ path: `${out}/03-mini.png` });
const d = await session('admin@demo.local', { colorScheme: 'dark' });
await d.getByRole('button', { name: /^Theme:/ }).click(); await d.getByRole('menuitemradio', { name: 'Dark' }).click();
await d.goto(B + '/analytics'); await d.waitForLoadState('networkidle'); await d.screenshot({ path: `${out}/04-dark.png` });
const mob = await session('manager@demo.local', { viewport: { width: 390, height: 844 } });
await mob.getByRole('button', { name: 'Open navigation' }).click(); await mob.waitForTimeout(400); await mob.screenshot({ path: `${out}/05-mobile-menu.png` });
await browser.close();
