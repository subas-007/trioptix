<script lang="ts" module>
	export interface CountBar {
		value: string;
		label: string;
		count: number;
		/** A filtered list with these items, when there is one. */
		href?: string;
	}
</script>

<script lang="ts">
	/**
	 * Counts per category as a bar list: one hue (the bars carry magnitude, the label carries identity),
	 * every bar named and counted in text, so the list is its own table view.
	 */
	let { bars, label }: { bars: CountBar[]; label: string } = $props();
	const max = $derived(Math.max(1, ...bars.map((b) => b.count)));
</script>

<ul class="flex flex-col gap-3" aria-label={label}>
	{#each bars as bar (bar.value)}
		<li class="grid grid-cols-[minmax(8rem,12rem)_1fr_3rem] items-center gap-3 text-sm">
			{#if bar.href && bar.count > 0}
				<a class="link truncate" href={bar.href}>{bar.label}</a>
			{:else}
				<span class="truncate text-text">{bar.label}</span>
			{/if}
			<span aria-hidden="true" class="h-2 overflow-hidden rounded-sm bg-page">
				<span class="block h-full rounded-sm bg-primary" style:width="{(100 * bar.count) / max}%"></span>
			</span>
			<span class="text-right font-medium text-text tabular-nums">
				{bar.count}
			</span>
		</li>
	{/each}
</ul>
