<script lang="ts" module>
	/** A requirement result's colour pair (docs/12 status colours); the label is always shown. */
	export const RESULT_TONE: Record<string, string> = {
		compliant: 'bg-success-bg text-success-fg',
		partially_compliant: 'bg-warning-bg text-warning-fg',
		non_compliant: 'bg-danger-bg text-danger-fg',
		not_applicable: 'bg-page text-text-muted',
		not_assessed: 'bg-page text-text-muted'
	};
</script>

<script lang="ts">
	/** A requirement result as its text label on its status colour (NFR-A11Y-02). */
	let { result, label }: { result: string; label: string } = $props();
</script>

<span
	class="inline-flex h-7 items-center rounded-sm border border-border px-2 text-sm whitespace-nowrap {RESULT_TONE[
		result
	] ?? RESULT_TONE.not_assessed}"
>
	{label}
</span>
