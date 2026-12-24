<script lang="ts">
	import Plus from '@lucide/svelte/icons/plus';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import MetricTile from '#lib/components/MetricTile.svelte';

	/** R3-5: custom metrics, each a count, sum or average over one list with its filters. */
	let { data } = $props();
</script>

<div class="flex max-w-6xl flex-col gap-4">
	<div class="flex flex-wrap items-start gap-4">
		<p class="hint max-w-3xl flex-1">{m.mt_intro()}</p>
		{#if data.canAdd}
			<a class="btn-primary" href="/metrics/new"><Plus aria-hidden="true" class="size-4" />{m.mt_new()}</a>
		{/if}
	</div>
	{#if data.metrics.length}
		<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
			{#each data.metrics as metric (metric.id)}
				<MetricTile {metric} />
			{/each}
		</div>
	{:else}
		<section class="card">
			<EmptyState title={m.mt_empty()} body={m.mt_intro()} />
		</section>
	{/if}
</div>
