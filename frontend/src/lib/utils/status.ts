/**
 * The colour of a status in a list (UI review 2026-12-23), by its value, across models: done or
 * healthy is green, under way is blue, waiting or weakened is amber, a problem is red, and not
 * started or retired is grey. Always shown with its label (NFR-A11Y-02).
 */
export const STATUS_TONES: Record<string, string> = {
	active: 'bg-low-bg text-low-fg',
	done: 'bg-low-bg text-low-fg',
	approved: 'bg-low-bg text-low-fg',
	closed: 'bg-low-bg text-low-fg',
	fixed: 'bg-low-bg text-low-fg',
	mitigated: 'bg-low-bg text-low-fg',
	not_exploitable: 'bg-low-bg text-low-fg',
	unaffected: 'bg-low-bg text-low-fg',
	in_prod: 'bg-low-bg text-low-fg',
	ok: 'bg-low-bg text-low-fg',
	in_progress: 'bg-primary-subtle text-primary-hover',
	in_review: 'bg-primary-subtle text-primary-hover',
	in_design: 'bg-primary-subtle text-primary-hover',
	in_dev: 'bg-primary-subtle text-primary-hover',
	on_hold: 'bg-medium-bg text-medium-fg',
	degraded: 'bg-medium-bg text-medium-fg',
	missing: 'bg-medium-bg text-medium-fg',
	potential: 'bg-medium-bg text-medium-fg',
	submitted: 'bg-medium-bg text-medium-fg',
	rejected: 'bg-critical-bg text-critical-fg',
	expired: 'bg-critical-bg text-critical-fg',
	exploitable: 'bg-critical-bg text-critical-fg',
	changes_requested: 'bg-critical-bg text-critical-fg',
	failing: 'bg-critical-bg text-critical-fg'
};

/** Grey: to do, planned, draft, deprecated, undefined, end of life and anything not listed. */
export const NEUTRAL_TONE = 'bg-page text-text-muted';

export function statusTone(value: unknown): string {
	return (typeof value === 'string' && STATUS_TONES[value]) || NEUTRAL_TONE;
}
