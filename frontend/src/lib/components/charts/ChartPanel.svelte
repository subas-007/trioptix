<script lang="ts">
	import type { Snippet } from 'svelte';
	import Table2 from '@lucide/svelte/icons/table-2';
	import { m } from '#lib/paraglide/messages.js';

	/**
	 * A chart in a card (release 2, request 7): its title and what it shows, a switch between the
	 * chart and the same numbers as a table, and an empty state in place of an empty chart. The
	 * switch keeps one name, "Table", and says whether it is on (aria-pressed): a toggle whose name
	 * also changed would be announced as "Chart, pressed". `actions` holds controls of this chart
	 * alone (the risk trend's range); `busy` dims the chart while its data reloads.
	 */
	let {
		id,
		title,
		description,
		empty,
		emptyText,
		chart,
		table,
		footer,
		actions,
		busy = false
	}: {
		id: string;
		title: string;
		description: string;
		empty: boolean;
		emptyText: string;
		chart: Snippet;
		table: Snippet;
		footer?: Snippet;
		actions?: Snippet;
		busy?: boolean;
	} = $props();

	let asTable = $state(false);
</script>

<section class="card flex flex-col p-6" aria-labelledby="{id}-title" aria-busy={busy}>
	<div class="flex items-start justify-between gap-4">
		<div class="min-w-0">
			<h3 id="{id}-title" class="text-base font-semibold text-text">{title}</h3>
			<p class="mt-1 text-sm text-text-muted">{description}</p>
		</div>
		{#if !empty}
			<button
				type="button"
				class="btn-ghost h-8 shrink-0 aria-pressed:bg-primary-subtle aria-pressed:text-primary-hover"
				aria-pressed={asTable}
				onclick={() => (asTable = !asTable)}
			>
				<Table2 aria-hidden="true" class="size-4" />{m.exec_show_table()}
			</button>
		{/if}
	</div>
	{#if actions}
		<div class="mt-4">{@render actions()}</div>
	{/if}
	<div class={['mt-4 flex-1 transition-opacity', busy && 'opacity-50']}>
		{#if empty}
			<p
				class="flex h-full min-h-32 items-center justify-center rounded-md border border-dashed border-border px-4 text-center text-sm text-text-muted"
			>
				{emptyText}
			</p>
		{:else if asTable}
			<div class="overflow-x-auto">{@render table()}</div>
		{:else}
			{@render chart()}
		{/if}
	</div>
	{#if footer && !empty}
		<div class="mt-4 border-t border-border pt-4 text-sm text-text-muted">{@render footer()}</div>
	{/if}
</section>
