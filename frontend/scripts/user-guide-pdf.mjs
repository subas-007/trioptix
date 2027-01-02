// Builds the user reference guide (docs/user-guide/*.md) into one PDF that the app serves from
// Help & docs: static/docs/trioptix-user-guide.pdf. Run it after changing the guide:
//   pnpm run guide:pdf
// It uses marked (build time only) and the Playwright Chromium the end-to-end tests already use.
import { readFileSync, readdirSync, mkdirSync, statSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Marked } from 'marked';
import { chromium } from '@playwright/test';

const here = dirname(fileURLToPath(import.meta.url));
const frontend = resolve(here, '..');
const guide = resolve(frontend, '../docs/user-guide');
const out = resolve(frontend, 'static/docs/trioptix-user-guide.pdf');
const version = JSON.parse(readFileSync(join(frontend, 'package.json'), 'utf8')).version ?? '';

// README first (the contents), then the chapters in their numbered order.
const files = [
	'README.md',
	...readdirSync(guide)
		.filter((f) => /^\d\d-.*\.md$/.test(f))
		.sort()
];
const key = (file) => file.replace(/\.md$/, '').toLowerCase();

// GitHub's heading ids, so the links written for GitHub keep working inside the PDF.
const slug = (text) =>
	text
		.trim()
		.toLowerCase()
		.replace(/<[^>]+>/g, '')
		.replace(/[^\p{L}\p{N}\s-]/gu, '')
		.replace(/\s/g, '-');

const dataUri = (path, type) => `data:${type};base64,${readFileSync(path).toString('base64')}`;

const escapeAttr = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');

function href(target, current) {
	if (/^(https?:|mailto:)/.test(target)) return target;
	if (target.startsWith('images/')) return dataUri(join(guide, target), 'image/png');
	const [file, anchor] = target.split('#');
	if (file && !file.endsWith('.md')) return target;
	const chapter = file ? key(file) : current;
	return `#${chapter}--${anchor || 'top'}`;
}

function chapterHtml(file) {
	const current = key(file);
	let md = readFileSync(join(guide, file), 'utf8');
	// The Previous / Next line at the end of each chapter is for reading on GitHub.
	md = md.replace(/^Previous: .*$/gm, '').replace(/^Back to the \[contents\].*$/gm, '');
	// The download note points at this PDF: inside the PDF it has no use.
	md = md.replace(/^\*\*Download a copy\.\*\*[\s\S]*?\n\n/m, '');
	// Anchors written as raw HTML, and image paths inside raw HTML (the tour table).
	md = md
		.replace(/<a id="([^"]+)"><\/a>/g, (_, id) => `<a id="${current}--${id}"></a>`)
		.replace(/src="(images\/[^"]+)"/g, (_, p) => `src="${href(p, current)}"`);
	const marked = new Marked({
		gfm: true,
		renderer: {
			heading({ tokens, depth, text }) {
				return `<h${depth} id="${current}--${slug(text)}">${this.parser.parseInline(tokens)}</h${depth}>\n`;
			},
			link({ href: target, title, tokens }) {
				const t = title ? ` title="${escapeAttr(title)}"` : '';
				return `<a href="${escapeAttr(href(target, current))}"${t}>${this.parser.parseInline(tokens)}</a>`;
			},
			image({ href: target, text }) {
				return `<img src="${escapeAttr(href(target, current))}" alt="${escapeAttr(text)}">`;
			}
		}
	});
	return `<section class="chapter" id="${current}--top">${marked.parse(md)}</section>`;
}

const font = (name) =>
	dataUri(join(frontend, 'node_modules/@fontsource-variable/inter/files', name), 'font/woff2');
const logo = dataUri(join(frontend, 'static/brand/logo.png'), 'image/png');
const today = new Date().toISOString().slice(0, 10);

const html = `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Trioptix user reference guide</title>
<style>
@font-face { font-family: Inter; font-weight: 100 900; src: url(${font('inter-latin-wght-normal.woff2')}) format('woff2'); }
@font-face { font-family: Inter; font-style: italic; font-weight: 100 900; src: url(${font('inter-latin-wght-italic.woff2')}) format('woff2'); }
@page { size: A4; margin: 18mm 16mm 20mm; }
html { font-family: Inter, system-ui, sans-serif; font-size: 10pt; line-height: 1.5; color: #0f172a; }
body { margin: 0; }
/* The cover: the wordmark top left, the title in the upper third, version and date at the foot. */
.cover { height: 250mm; display: flex; flex-direction: column; }
.cover img.wordmark { width: 60mm; height: auto; margin: 0; border: 0; border-radius: 0; }
.cover .title { margin-top: 68mm; }
.cover .rule { width: 16mm; height: 1.2mm; background: #0b5bd3; margin-bottom: 7mm; }
.cover h1 { font-size: 30pt; line-height: 1.15; margin: 0 0 4mm; padding: 0; border: 0; }
.cover .lead { font-size: 12pt; color: #475569; max-width: 125mm; margin: 0; }
.cover .meta { margin: auto 0 0; padding-top: 4mm; border-top: 1px solid #cbd5e1;
      display: flex; justify-content: space-between; font-size: 9pt; color: #475569; }
.chapter { break-before: page; }
h1 { font-size: 20pt; border-bottom: 2px solid #0b5bd3; padding-bottom: 2mm; }
h2 { font-size: 14pt; margin-top: 8mm; break-after: avoid; }
h3 { font-size: 11.5pt; margin-top: 6mm; break-after: avoid; }
a { color: #0b5bd3; text-decoration: none; }
img { max-width: 100%; max-height: 225mm; object-fit: contain; display: block; margin: 3mm auto;
      border: 1px solid #cbd5e1; border-radius: 2px; break-inside: avoid; }
table { border-collapse: collapse; width: 100%; margin: 3mm 0; font-size: 9pt; }
th, td { border: 1px solid #cbd5e1; padding: 1.5mm 2mm; text-align: left; vertical-align: top; }
th { background: #eef2f8; }
tr { break-inside: avoid; }
td img { max-height: 60mm; }
code { font-family: Consolas, 'Courier New', monospace; font-size: 9pt; background: #f1f5f9; padding: 0 1mm; border-radius: 2px; }
pre { background: #f1f5f9; padding: 3mm; border-radius: 2px; white-space: pre-wrap; break-inside: avoid; }
pre code { background: none; padding: 0; }
blockquote { margin: 3mm 0; padding: 2mm 4mm; border-left: 3px solid #0b5bd3; background: #f5f8fd; }
blockquote p { margin: 1mm 0; }
hr { display: none; }
</style></head><body>
<section class="cover">
  <img class="wordmark" src="${logo}" alt="Trioptix" data-keep>
  <div class="title">
    <div class="rule"></div>
    <h1>User reference guide</h1>
    <p class="lead">Every page of Trioptix, step by step, with screenshots from a test installation that holds only synthetic data.</p>
  </div>
  <p class="meta"><span>Version ${escapeAttr(version)}</span><span>${today}</span></p>
</section>
${files.map(chapterHtml).join('\n')}
</body></html>`;

const browser = await chromium.launch();
try {
	const page = await browser.newPage();
	await page.setContent(html, { waitUntil: 'load' });
	// Screenshots as JPEG keep the file small enough to download; the text in them stays readable.
	await page.evaluate(async () => {
		await document.fonts.ready;
		for (const img of Array.from(document.images)) {
			if (!img.complete) await new Promise((r) => img.addEventListener('load', r, { once: true }));
			if (!img.src.startsWith('data:image/png') || img.hasAttribute('data-keep')) continue;
			const c = document.createElement('canvas');
			// 1200 px across the A4 text width is about 170 dpi: sharp in print, and a smaller file.
			const scale = Math.min(1, 1200 / img.naturalWidth);
			c.width = Math.round(img.naturalWidth * scale);
			c.height = Math.round(img.naturalHeight * scale);
			const ctx = c.getContext('2d');
			ctx.fillStyle = '#ffffff';
			ctx.fillRect(0, 0, c.width, c.height);
			ctx.drawImage(img, 0, 0, c.width, c.height);
			img.src = c.toDataURL('image/jpeg', 0.78);
			await img.decode();
		}
	});
	mkdirSync(dirname(out), { recursive: true });
	await page.pdf({
		path: out,
		format: 'A4',
		printBackground: true,
		outline: true,
		tagged: true,
		displayHeaderFooter: true,
		headerTemplate: '<span></span>',
		footerTemplate:
			'<div style="font: 8pt Inter, sans-serif; color: #64748b; width: 100%; padding: 0 16mm; display: flex; justify-content: space-between;">' +
			'<span>Trioptix user reference guide</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>',
		margin: { top: '18mm', bottom: '20mm', left: '16mm', right: '16mm' }
	});
} finally {
	await browser.close();
}
console.log(`Wrote ${out} (${(statSync(out).size / 1024 / 1024).toFixed(1)} MB)`);
