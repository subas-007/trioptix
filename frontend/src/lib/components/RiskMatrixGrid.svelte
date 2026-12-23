<script lang="ts" module>
	export interface ScaleItem {
		id: number;
		abbreviation?: string;
		name: string;
		description?: string;
		hexcolor?: string;
	}

	export interface MatrixDefinition {
		probability: ScaleItem[];
		impact: ScaleItem[];
		risk: ScaleItem[];
		grid: number[][];
	}

	/** §7.8: grid[probability][impact] = risk id; anything else cannot be drawn. */
	export function isDrawable(d: MatrixDefinition | null | undefined): d is MatrixDefinition {
		if (!d || !Array.isArray(d.grid) || !d.probability?.length || !d.impact?.length) return false;
		const risks = new Set(d.risk?.map((r) => r.id));
		return (
			d.grid.length === d.probability.length &&
			d.grid.every((row) => row.length === d.impact.length && row.every((v) => risks.has(v)))
		);
	}
</script>

<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';

	/**
	 * The probability × impact grid of a risk matrix. Every cell names its level in text; the library's
	 * colour is a decorative swatch beside it, never the only signal (Spec §11.4).
	 */
	let { definition }: { definition: MatrixDefinition } = $props();

	const riskById = $derived(new Map(definition.risk.map((r) => [r.id, r])));
	// The most likely row on top, as risk matrices are usually read.
	const rows = $derived([...definition.probability].reverse());
	const riskAt = (p: number, i: number) => riskById.get(definition.grid[p]?.[i] ?? -1);
</script>

{#snippet swatch(color: string | undefined)}
	{#if color}
		<span aria-hidden="true" class="inline-block size-3 shrink-0 rounded-sm" style:background-color={color}
		></span>
	{/if}
{/snippet}

<div class="flex flex-col gap-6">
	<div class="relative overflow-x-auto">
		<table class="w-full text-left text-sm">
			<caption class="px-4 pb-3 text-left text-text-muted">{m.matrix_caption()}</caption>
			<thead class="border-b border-border bg-page text-text-muted">
				<tr>
					<th scope="col" class="h-10 px-4 font-medium">
						{m.matrix_probability()} <span aria-hidden="true">/</span><span class="sr-only">
							{m.matrix_and()}
						</span>
						{m.matrix_impact()}
					</th>
					{#each definition.impact as impact (impact.id)}
						<th scope="col" class="h-10 px-4 font-medium">{impact.name}</th>
					{/each}
				</tr>
			</thead>
			<tbody>
				{#each rows as probability (probability.id)}
					<tr class="border-b border-border last:border-0">
						<th scope="row" class="h-11 px-4 font-medium text-text-muted">{probability.name}</th>
						{#each definition.impact as impact (impact.id)}
							<td class="h-11 px-4 text-text">
								<span class="inline-flex items-center gap-2">
									{@render swatch(riskAt(probability.id, impact.id)?.hexcolor)}
									{riskAt(probability.id, impact.id)?.name}
								</span>
							</td>
						{/each}
					</tr>
				{/each}
			</tbody>
		</table>
	</div>

	<div class="px-4 pb-4">
		<h3 class="mb-2 text-sm font-semibold text-text">{m.matrix_legend()}</h3>
		<ul class="flex flex-col gap-2">
			{#each definition.risk as risk (risk.id)}
				<li class="flex items-start gap-2 text-sm text-text">
					<span class="mt-1">{@render swatch(risk.hexcolor)}</span>
					<span>
						<span class="font-medium">{risk.name}</span>
						{#if risk.description}<span class="text-text-muted"> — {risk.description}</span>{/if}
					</span>
				</li>
			{/each}
		</ul>
	</div>
</div>
