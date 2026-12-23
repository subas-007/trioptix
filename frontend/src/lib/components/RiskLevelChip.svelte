<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import { TONE_CLASS, toneOf, type RiskLevel } from '#lib/utils/risk.ts';

	/** A risk level as its matrix names it, on the theme's Low … Critical pair (NFR-A11Y-02). */
	let { level }: { level: RiskLevel | null | undefined } = $props();
</script>

<span
	class="inline-flex h-7 items-center rounded-sm border border-border px-2 text-sm whitespace-nowrap {TONE_CLASS[
		toneOf(level)
	]}"
>
	{level?.name ?? m.risk_not_rated()}
</span>
