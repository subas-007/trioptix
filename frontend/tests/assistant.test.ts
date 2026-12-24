import { describe, expect, it } from 'vitest';
import { MAX_TURNS, reasonOf, sendable, type Turn } from '../src/lib/utils/assistant.ts';

const q = (content: string): Turn => ({ role: 'user', content });
const a = (content: string, failed = false): Turn => ({ role: 'assistant', content, failed });

describe('sendable', () => {
	it('sends the conversation, ending with the question', () => {
		expect(sendable([q('Hi'), a('Hello'), q('Controls?')])).toEqual([
			{ role: 'user', content: 'Hi' },
			{ role: 'assistant', content: 'Hello' },
			{ role: 'user', content: 'Controls?' }
		]);
	});
	it('leaves out a failed answer and the question it failed on', () => {
		expect(sendable([q('One'), a('Error', true), q('Two')]).map((t) => t.content)).toEqual(['Two']);
	});
	it('keeps at most the recent turns, starting with a question', () => {
		const long = Array.from({ length: 30 }, (_, i) => (i % 2 ? a(`a${i}`) : q(`q${i}`)));
		const sent = sendable([...long, q('last')]);
		expect(sent.length).toBeLessThanOrEqual(MAX_TURNS);
		expect(sent[0]!.role).toBe('user');
		expect(sent.at(-1)!.content).toBe('last');
	});
});

describe('reasonOf', () => {
	it('reads detail, field errors, or falls back', () => {
		expect(reasonOf({ detail: 'Off' }, 'x')).toEqual(['Off']);
		expect(reasonOf({ messages: ['Too long'] }, 'x')).toEqual(['Too long']);
		expect(reasonOf(null, 'x')).toEqual(['x']);
	});
});
