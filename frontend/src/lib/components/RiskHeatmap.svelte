<script lang="ts" module>
	export interface HeatCell {
		probability: number;
		impact: number;
		count: number;
	}
</script>

<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import type { MatrixDefinition, ScaleItem } from './RiskMatrixGrid.svelte';
	import { TONE_CLASS, levelOf, toneOf, type RiskLevel } from '#lib/utils/risk.ts';

	/**
	 * Scenarios per probability × impact cell (Spec §11.3 item 6). A cell with scenarios is a toggle
	 * button that filters the list; every cell names its level in text, never by colour alone.
	 */
	let {
		definition,
		cells,
		caption,
		selected = null,
		onselect
	}: {
		definition: MatrixDefinition;
		cells: HeatCell[];
		caption: string;
		selected?: { probability: number; impact: number } | null;
		onselect?: (cell: { probability: number; impact: number } | null) => void;
	} = $props();

	const counts = $derived(new Map(cells.map((c) => [`${c.probability}:${c.impact}`, c.count])));
	const rows = $derived([...definition.probability].reverse());
	const isSelected = (p: number, i: number) => selected?.probability === p && selected?.impact === i;
</script>

<!-- A scrollable region is reachable by keyboard (it may be wider than its card on small screens). -->
<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<div class="relative overflow-x-auto" role="region" aria-label={caption} tabindex="0">
	<table class="w-full text-left text-sm">
		<caption class="px-4 pb-3 text-left text-text-muted">{caption}</caption>
		<thead class="border-b border-border bg-page text-text-muted">
			<tr>
				<th scope="col" class="h-10 px-4 font-medium">
					{m.matrix_probability()} <span aria-hidden="true">/</span><span class="sr-only">
						{m.matrix_and()}
					</span>
					{m.matrix_impact()}
				</th>
				{#each definition.impact as impact (impact.id)}
					<th scope="col" class="h-10 px-2 font-medium">{impact.name}</th>
				{/each}
			</tr>
		</thead>
		<tbody>
			{#each rows as probability (probability.id)}
				<tr class="border-b border-border last:border-0">
					<th scope="row" class="h-14 px-4 font-medium text-text-muted">{probability.name}</th>
					{#each definition.impact as impact (impact.id)}
						{@render cell(
							probability,
							impact,
							levelOf(definition, probability.id, impact.id),
							counts.get(`${probability.id}:${impact.id}`) ?? 0
						)}
					{/each}
				</tr>
			{/each}
		</tbody>
	</table>
</div>

{#snippet cell(probability: ScaleItem, impact: ScaleItem, level: RiskLevel | null, count: number)}
	<td class="h-14 p-1">
		{#if count > 0 && onselect}
			<button
				type="button"
				class="flex h-12 w-full min-w-16 cursor-pointer flex-col items-center justify-center rounded-sm border text-sm {TONE_CLASS[
					toneOf(level)
				]} {isSelected(probability.id, impact.id)
					? 'border-2 border-primary'
					: 'border-border hover:border-primary'}"
				aria-pressed={isSelected(probability.id, impact.id)}
				aria-label={m.heat_cell_label({
					probability: probability.name,
					impact: impact.name,
					level: level?.name ?? '',
					count
				})}
				onclick={() =>
					onselect(
						isSelected(probability.id, impact.id) ? null : { probability: probability.id, impact: impact.id }
					)}
			>
				<span class="font-semibold">{count}</span>
				<span>{level?.name}</span>
			</button>
		{:else}
			<div
				class="flex h-12 w-full min-w-16 flex-col items-center justify-center rounded-sm border border-border text-sm {TONE_CLASS[
					toneOf(level)
				]}"
			>
				<span class="font-semibold">{count}</span>
				<span>{level?.name}</span>
			</div>
		{/if}
	</td>
{/snippet}
