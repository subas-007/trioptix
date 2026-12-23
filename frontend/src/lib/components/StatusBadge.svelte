<script lang="ts">
	import { statusTone } from '#lib/utils/status.ts';

	/** A status as its text label on its colour (NFR-A11Y-02), the list's counterpart of ResultBadge. */
	let { value, label }: { value: unknown; label: string } = $props();
</script>

<span
	class="inline-flex h-6 items-center rounded-sm border border-border px-2 text-xs font-medium whitespace-nowrap {statusTone(
		value
	)}"
>
	{label}
</span>
