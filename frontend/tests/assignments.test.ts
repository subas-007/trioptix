/** Assignments (FR-ASG-01…10): action names and endpoints, editable states, refusal messages. */
import { describe, expect, it, vi } from 'vitest';

vi.mock('#lib/server/backend.ts', async () => {
	const real = await vi.importActual<typeof import('../src/lib/server/backend.ts')>(
		'../src/lib/server/backend.ts'
	);
	return { ...real, api: vi.fn() };
});

import { assignmentError } from '../src/lib/server/assignments.ts';
import {
	ACTION_PATH,
	STATUS_TONE,
	actionLabel,
	isEditable,
	isTransitionAction
} from '../src/lib/utils/assignments.ts';

describe('assignments', () => {
	it('maps every transition to its endpoint (Spec §9.2)', () => {
		expect(ACTION_PATH).toEqual({
			start: 'start',
			submit: 'submit',
			request_changes: 'request-changes',
			close: 'close',
			reopen: 'reopen',
			reopen_for_editing: 'reopen-for-editing'
		});
		expect(isTransitionAction('close')).toBe(true);
		expect(isTransitionAction('delete')).toBe(false);
		for (const action of Object.keys(ACTION_PATH)) {
			expect(actionLabel(action as keyof typeof ACTION_PATH)).not.toBe('');
		}
	});

	it('lets assignees work only while in progress or with changes requested (LG-04)', () => {
		expect(Object.keys(STATUS_TONE).filter((s) => isEditable(s as never))).toEqual([
			'in_progress',
			'changes_requested'
		]);
	});

	it('names the missing requirements of a blocked submit, else joins the messages', () => {
		const gaps = assignmentError({
			detail: 'All assigned requirements…',
			missing: ['GOV-1', 'ACC-2']
		} as never);
		expect(gaps).toContain('GOV-1, ACC-2');
		expect(assignmentError({ detail: 'Invalid transition from draft to closed.' })).toBe(
			'Invalid transition from draft to closed.'
		);
		expect(assignmentError({ notes: ['Say what needs to change.'] })).toBe('Say what needs to change.');
		expect(assignmentError(null)).not.toBe('');
	});
});
