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
	 * Scenarios per probability × impact cell (Spec §11.3 item 6). A cell with scenarios filters the
	 * list (`onselect`, a toggle button) or opens it (`hrefFor`, a link); every cell names its level
	 * in text, never by colour alone. Below 640 px the grid, wider than a phone, becomes the list of
	 * its cells with scenarios, most severe first.
	 */
	let {
		definition,
		cells,
		caption,
		selected = null,
		onselect,
		hrefFor
	}: {
		definition: MatrixDefinition;
		cells: HeatCell[];
		caption: string;
		selected?: { probability: number; impact: number } | null;
		onselect?: (cell: { probability: number; impact: number } | null) => void;
		/** Where a cell with scenarios leads, given its probability and impact and its readable name. */
		hrefFor?: (cell: { probability: number; impact: number }, name: string) => string;
	} = $props();

	const counts = $derived(new Map(cells.map((c) => [`${c.probability}:${c.impact}`, c.count])));
	const rows = $derived([...definition.probability].reverse());
	const isSelected = (p: number, i: number) => selected?.probability === p && selected?.impact === i;
	const scale = (items: ScaleItem[], id: number) => items.find((s) => s.id === id)?.name ?? String(id);
	const nameOf = (p: number, i: number) =>
		m.heat_cell_name({ probability: scale(definition.probability, p), impact: scale(definition.impact, i) });

	/** The cells with scenarios, most severe level first, then the most scenarios. */
	const filled = $derived(
		cells
			.filter((c) => c.count > 0)
			.map((c) => {
				const level = levelOf(definition, c.probability, c.impact);
				const probability = scale(definition.probability, c.probability);
				const impact = scale(definition.impact, c.impact);
				return {
					...c,
					level,
					name: nameOf(c.probability, c.impact),
					label: m.heat_cell_open({ count: c.count, level: level?.name ?? '', probability, impact })
				};
			})
			.sort((a, b) => (b.level?.id ?? -1) - (a.level?.id ?? -1) || b.count - a.count)
	);
	/** The grid is a keyboard stop only while it is wider than its card and so needs scrolling. */
	let region: HTMLDivElement | undefined = $state();
	let scrolls = $state(false);
	$effect(() => {
		if (!region) return;
		const el = region;
		const measure = () => (scrolls = el.scrollWidth > el.clientWidth);
		measure();
		const observer = new ResizeObserver(measure);
		observer.observe(el);
		return () => observer.disconnect();
	});
	const BOX = 'flex h-12 w-full min-w-16 flex-col items-center justify-center rounded-sm border text-sm';
	const toggle = (p: number, i: number) =>
		onselect?.(isSelected(p, i) ? null : { probability: p, impact: i });
</script>

<!-- A region that scrolls is reachable by keyboard; one that fits its card is not a stop. -->
<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<div
	bind:this={region}
	class="relative hidden overflow-x-auto sm:block"
	role="region"
	aria-label={caption}
	tabindex={scrolls ? 0 : undefined}
>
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

<!-- Phones: the cells with scenarios as a list, so none is cut off at the edge of the screen. -->
<section class="sm:hidden" aria-label={caption}>
	<p class="pb-3 text-sm text-text-muted">{caption}</p>
	{#if filled.length === 0}
		<p class="text-sm text-text-muted">{m.heat_cells_empty()}</p>
	{:else}
		<ul class="flex flex-col gap-2">
			{#each filled as c (`${c.probability}:${c.impact}`)}
				<li>
					{#if hrefFor}
						<a
							class="flex min-h-12 items-center gap-3 rounded-sm border border-border px-3 hover:border-primary"
							href={hrefFor(c, c.name)}
							aria-label={c.label}
						>
							{@render row(c.level, c.count, c.name)}
						</a>
					{:else if onselect}
						<button
							type="button"
							class="flex min-h-12 w-full cursor-pointer items-center gap-3 rounded-sm border px-3 text-left {isSelected(
								c.probability,
								c.impact
							)
								? 'border-2 border-primary'
								: 'border-border hover:border-primary'}"
							aria-pressed={isSelected(c.probability, c.impact)}
							onclick={() => toggle(c.probability, c.impact)}
						>
							{@render row(c.level, c.count, c.name)}
						</button>
					{:else}
						<div class="flex min-h-12 items-center gap-3 rounded-sm border border-border px-3">
							{@render row(c.level, c.count, c.name)}
						</div>
					{/if}
				</li>
			{/each}
		</ul>
	{/if}
</section>

{#snippet row(level: RiskLevel | null, count: number, name: string)}
	<span class="inline-flex h-7 shrink-0 items-center rounded-sm px-2 text-sm {TONE_CLASS[toneOf(level)]}">
		<span class="font-semibold tabular-nums">{count}</span>&nbsp;{level?.name}
	</span>
	<span class="min-w-0 flex-1 text-sm text-text">{name}</span>
{/snippet}

{#snippet cell(probability: ScaleItem, impact: ScaleItem, level: RiskLevel | null, count: number)}
	<td class="h-14 p-1">
		{#if count > 0 && onselect}
			<button
				type="button"
				class="{BOX} cursor-pointer {TONE_CLASS[toneOf(level)]} {isSelected(probability.id, impact.id)
					? 'border-2 border-primary'
					: 'border-border hover:border-primary'}"
				aria-pressed={isSelected(probability.id, impact.id)}
				aria-label={m.heat_cell_label({
					probability: probability.name,
					impact: impact.name,
					level: level?.name ?? '',
					count
				})}
				onclick={() => toggle(probability.id, impact.id)}
			>
				<span class="text-base font-semibold tabular-nums">{count}</span>
				<span>{level?.name}</span>
			</button>
		{:else if count > 0 && hrefFor}
			<a
				class="{BOX} {TONE_CLASS[toneOf(level)]} border-border hover:border-primary"
				href={hrefFor({ probability: probability.id, impact: impact.id }, nameOf(probability.id, impact.id))}
				aria-label={m.heat_cell_open({
					probability: probability.name,
					impact: impact.name,
					level: level?.name ?? '',
					count
				})}
			>
				<span class="text-base font-semibold tabular-nums">{count}</span>
				<span>{level?.name}</span>
			</a>
		{:else}
			<!-- Only a cell with scenarios wears its level's colour: an empty one is the plain surface with
			     its level named small, so the occupied cells are what the eye finds. -->
			{#if count > 0}
				<div class="{BOX} border-border {TONE_CLASS[toneOf(level)]}">
					<span class="text-base font-semibold tabular-nums">{count}</span>
					<span>{level?.name}</span>
				</div>
			{:else}
				<div class="{BOX} border-border bg-surface text-text-muted">
					<span class="sr-only">0</span>
					<span class="text-xs">{level?.name}</span>
				</div>
			{/if}
		{/if}
	</td>
{/snippet}
