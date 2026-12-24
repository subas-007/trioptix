/**
 * French messages (R2-7). Since R3 (owner's decision, 2026-12-24) French is not extended: a new
 * message may exist in English only, and the French screen then shows the English text (Paraglide
 * falls back to the base locale). What French does have must still match English.
 */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

type Message = string | { match: Record<string, string> }[];
const load = (locale: string): Record<string, Message> =>
	JSON.parse(readFileSync(resolve(process.cwd(), 'messages', `${locale}.json`), 'utf-8')) as Record<
		string,
		Message
	>;

const en = load('en');
const fr = load('fr');
const keys = (o: Record<string, Message>) => Object.keys(o).filter((k) => k !== '$schema');
const texts = (m: Message): string[] =>
	typeof m === 'string' ? [m] : m.flatMap((v) => Object.values(v.match));
const placeholders = (m: Message) =>
	[...new Set(texts(m).flatMap((t) => [...t.matchAll(/\{(\w+)\}/g)].map((x) => x[1])))].sort();

describe('French messages (R2-7)', () => {
	it('has no key that English lacks', () => {
		expect(keys(fr).filter((k) => !(k in en))).toEqual([]);
	});

	it('keeps the placeholders and leaves nothing empty', () => {
		const wrong = keys(en).filter(
			(k) =>
				k in fr &&
				(JSON.stringify(placeholders(fr[k]!)) !== JSON.stringify(placeholders(en[k]!)) ||
					texts(fr[k]!).some((t) => !t.trim()))
		);
		expect(wrong).toEqual([]);
	});

	it('has the same plural shapes', () => {
		const plural = keys(en).filter((k) => typeof en[k] !== 'string' && k in fr);
		for (const k of plural) {
			expect(typeof fr[k], k).toBe('object');
			const enMatch = Object.keys((en[k] as { match: object }[])[0]!.match);
			expect(Object.keys((fr[k] as { match: object }[])[0]!.match), k).toEqual(enMatch);
		}
	});
});
