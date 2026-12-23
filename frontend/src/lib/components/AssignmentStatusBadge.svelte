<script lang="ts">
	import { STATUS_TONE, type AssignmentStatus } from '#lib/utils/assignments.ts';

	/** An assignment's status as its text label on its status colour (NFR-A11Y-02), like ResultBadge. */
	let { status, label }: { status: AssignmentStatus; label: string } = $props();
</script>

<span
	class="inline-flex h-7 items-center rounded-sm border border-border px-2 text-sm whitespace-nowrap {STATUS_TONE[
		status
	] ?? STATUS_TONE.draft}"
>
	{label}
</span>
