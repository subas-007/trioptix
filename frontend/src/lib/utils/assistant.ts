/**
 * R3-7 AI assistant: the conversation kept in the page. The API keeps nothing, so each question
 * sends the recent text of the conversation with it.
 */

export interface AssistantStatus {
	available: boolean;
	model: string;
	notice: string;
	can_configure: boolean;
}

export interface Source {
	id: string;
	ref_id: string;
	name: string;
	link: string;
}

export interface Turn {
	role: 'user' | 'assistant';
	content: string;
	sources?: Source[];
	/** An answer that failed: shown, but not sent back as part of the conversation. */
	failed?: boolean;
}

export const MAX_TURNS = 20;
export const MAX_CHARS = 4000;

/**
 * What goes to the API: the last turns that alternate and start with a question, failed answers
 * (and the question they failed on) left out, at most MAX_TURNS.
 */
export function sendable(turns: Turn[]): { role: Turn['role']; content: string }[] {
	const kept: Turn[] = [];
	for (const [i, t] of turns.entries()) {
		if (t.failed) continue;
		if (t.role === 'user' && turns[i + 1]?.failed) continue;
		if (kept.at(-1)?.role === t.role) kept.pop();
		kept.push(t);
	}
	let recent = kept.slice(-MAX_TURNS);
	if (recent[0]?.role === 'assistant') recent = recent.slice(1);
	return recent.map((t) => ({ role: t.role, content: t.content.slice(0, MAX_CHARS) }));
}

/** The error the API sent back, as text to show. */
export function reasonOf(json: unknown, fallback: string): string[] {
	if (json && typeof json === 'object') {
		const body = json as Record<string, unknown>;
		if (typeof body.detail === 'string') return [body.detail];
		const all = Object.values(body)
			.flat()
			.filter((v): v is string => typeof v === 'string');
		if (all.length) return all;
	}
	return [fallback];
}
