/**
 * The colour of a status in a list (UI review 2026-12-23), by its value, across models: done or
 * healthy is green, under way is blue, waiting or weakened is amber, a problem is red, and not
 * started or retired is grey. Always shown with its label (NFR-A11Y-02).
 */
export const STATUS_TONES: Record<string, string> = {
	active: 'bg-success-bg text-success-fg',
	done: 'bg-success-bg text-success-fg',
	approved: 'bg-success-bg text-success-fg',
	closed: 'bg-success-bg text-success-fg',
	fixed: 'bg-success-bg text-success-fg',
	mitigated: 'bg-success-bg text-success-fg',
	not_exploitable: 'bg-success-bg text-success-fg',
	unaffected: 'bg-success-bg text-success-fg',
	in_prod: 'bg-success-bg text-success-fg',
	ok: 'bg-success-bg text-success-fg',
	delivered: 'bg-success-bg text-success-fg',
	accepted: 'bg-success-bg text-success-fg',
	validated: 'bg-success-bg text-success-fg',
	in_progress: 'bg-info-bg text-info-fg',
	open: 'bg-info-bg text-info-fg',
	in_review: 'bg-info-bg text-info-fg',
	in_design: 'bg-info-bg text-info-fg',
	in_dev: 'bg-info-bg text-info-fg',
	on_hold: 'bg-warning-bg text-warning-fg',
	degraded: 'bg-warning-bg text-warning-fg',
	missing: 'bg-warning-bg text-warning-fg',
	potential: 'bg-warning-bg text-warning-fg',
	submitted: 'bg-warning-bg text-warning-fg',
	pending: 'bg-warning-bg text-warning-fg',
	rejected: 'bg-danger-bg text-danger-fg',
	expired: 'bg-danger-bg text-danger-fg',
	exploitable: 'bg-danger-bg text-danger-fg',
	changes_requested: 'bg-danger-bg text-danger-fg',
	failing: 'bg-danger-bg text-danger-fg',
	failed: 'bg-danger-bg text-danger-fg'
};

/** Grey: to do, planned, draft, deprecated, undefined, end of life and anything not listed. */
export const NEUTRAL_TONE = 'bg-page text-text-muted';

export function statusTone(value: unknown): string {
	return (typeof value === 'string' && STATUS_TONES[value]) || NEUTRAL_TONE;
}
