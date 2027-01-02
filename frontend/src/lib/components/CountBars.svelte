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
	import { m } from '#lib/paraglide/messages.js';

	/**
	 * Counts per category as a bar list: one neutral hue (the bars carry magnitude, the label carries
	 * identity; the logo blue is kept for what can be acted on, DESIGN.md "One Blue"), every bar named
	 * and counted in text, so the list is its own table view. With `hideZero`, categories at 0 leave
	 * the list and are named on one muted line under it.
	 */
	let { bars, label, hideZero = false }: { bars: CountBar[]; label: string; hideZero?: boolean } = $props();
	const max = $derived(Math.max(1, ...bars.map((b) => b.count)));
	const shown = $derived(hideZero ? bars.filter((b) => b.count > 0) : bars);
	const zero = $derived(hideZero ? bars.filter((b) => b.count === 0) : []);
</script>

<ul class="flex flex-col gap-3" aria-label={label}>
	{#each shown as bar (bar.value)}
		<li class="grid grid-cols-[minmax(8rem,12rem)_1fr_3rem] items-center gap-3 text-sm">
			{#if bar.href && bar.count > 0}
				<a class="link truncate" href={bar.href}>{bar.label}</a>
			{:else}
				<span class="truncate text-text">{bar.label}</span>
			{/if}
			<span aria-hidden="true" class="h-2 overflow-hidden rounded-sm bg-page">
				<span class="block h-full rounded-sm bg-text-muted" style:width="{(100 * bar.count) / max}%"></span>
			</span>
			<span class="text-right font-medium text-text tabular-nums">
				{bar.count}
			</span>
		</li>
	{/each}
</ul>
{#if zero.length}
	<p class="mt-3 text-sm text-text-muted">
		{m.count_bars_none({ names: zero.map((b) => b.label).join(', ') })}
	</p>
{/if}
