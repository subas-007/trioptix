/** Requirement assignments (Spec §6.5, §7.6, §11.3 items 4–5). The API decides; this only names things. */
import { m } from '#lib/paraglide/messages.js';
import type { Ref } from '#lib/types.ts';

export interface Assignment {
	id: string;
	folder: Ref;
	compliance_assessment: Ref;
	framework: Ref;
	assignees: Ref[];
	/** R2-2: every member of these teams is an assignee too. */
	teams?: Ref[];
	requirement_assessments: Ref[];
	status: AssignmentStatus;
	requirements_count: number;
	assessed_count: number;
	progress: number;
	notes: string;
	created_at: string;
	updated_at: string;
	permissions?: { change: boolean; delete: boolean; actions: TransitionAction[] };
}

export interface AssignmentEvent {
	id: string;
	event_type: AssignmentStatus;
	event_actor: Ref | null;
	event_notes: string;
	created_at: string;
}

export type AssignmentStatus = 'draft' | 'in_progress' | 'submitted' | 'changes_requested' | 'closed';
export type TransitionAction =
	'start' | 'submit' | 'request_changes' | 'close' | 'reopen' | 'reopen_for_editing';

/** Action → its endpoint under /requirement-assignments/{id}/ (Spec §9.2). */
export const ACTION_PATH: Record<TransitionAction, string> = {
	start: 'start',
	submit: 'submit',
	request_changes: 'request-changes',
	close: 'close',
	reopen: 'reopen',
	reopen_for_editing: 'reopen-for-editing'
};

export function isTransitionAction(value: string): value is TransitionAction {
	return value in ACTION_PATH;
}

export function actionLabel(action: TransitionAction): string {
	return {
		start: m.asg_start,
		submit: m.asg_submit,
		request_changes: m.asg_request_changes,
		close: m.asg_close,
		reopen: m.asg_reopen,
		reopen_for_editing: m.asg_reopen_for_editing
	}[action]();
}

/** Status colour pairs from the same set as results (docs/12); the label is always shown. */
export const STATUS_TONE: Record<AssignmentStatus, string> = {
	draft: 'bg-page text-text-muted',
	in_progress: 'bg-info-bg text-info-fg',
	submitted: 'bg-warning-bg text-warning-fg',
	changes_requested: 'bg-danger-bg text-danger-fg',
	closed: 'bg-success-bg text-success-fg'
};

/** An assignee may submit (and edit its requirements) only in these states (LG-04). */
export function isEditable(status: AssignmentStatus): boolean {
	return status === 'in_progress' || status === 'changes_requested';
}
