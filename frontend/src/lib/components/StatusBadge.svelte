<script lang="ts">
	import { statusTone } from '#lib/utils/status.ts';

	/** A status as its text label on its colour (NFR-A11Y-02), the list's counterpart of ResultBadge. */
	let { value, label }: { value: unknown; label: string } = $props();
</script>

<!-- A rounded pill with a dot, so a state never reads as a risk level (square chips, severity
     colours): release 2, request 7. The border is the text colour, faint, for contrast on any row. -->
<span
	class="inline-flex h-6 items-center gap-1.5 rounded-full border border-current/25 px-2.5 text-xs font-medium whitespace-nowrap {statusTone(
		value
	)}"
>
	<span aria-hidden="true" class="size-1.5 shrink-0 rounded-full bg-current"></span>
	{label}
</span>
