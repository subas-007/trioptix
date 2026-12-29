/**
 * English only (owner's decision, 2026-12-24): French was removed. Every string still goes
 * through Paraglide (NFR-I18N-01), from messages/en.json alone.
 */
import { readdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

type Message = string | { match: Record<string, string> }[];
const root = process.cwd();
const en = JSON.parse(readFileSync(resolve(root, 'messages', 'en.json'), 'utf-8')) as Record<string, Message>;
const texts = (m: Message): string[] =>
	typeof m === 'string' ? [m] : m.flatMap((v) => Object.values(v.match));

describe('English only', () => {
	it('builds one locale from one message file', () => {
		const settings = JSON.parse(readFileSync(resolve(root, 'project.inlang', 'settings.json'), 'utf-8')) as {
			baseLocale: string;
			locales: string[];
		};
		expect(settings.baseLocale).toBe('en');
		expect(settings.locales).toEqual(['en']);
		expect(readdirSync(resolve(root, 'messages')).filter((f) => f.endsWith('.json'))).toEqual(['en.json']);
	});

	it('leaves no English message empty', () => {
		const empty = Object.keys(en).filter((k) => k !== '$schema' && texts(en[k]!).some((t) => !t.trim()));
		expect(empty).toEqual([]);
	});
});
