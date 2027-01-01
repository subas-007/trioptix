<script lang="ts" module>
	export interface AuditFigures {
		assessable_count: number;
		progress: number;
		results: Record<string, number>;
		compliance_percentage: number | null;
		score: number | null;
	}

	/** Solid fills for the distribution bar, in the status colours a result's badge uses (a result is a
	 * state, not a risk level: DESIGN.md "Status Is Not Risk"); each segment is named again, with its
	 * count, in the legend. */
	const FILL: Record<string, string> = {
		compliant: 'bg-success-fg',
		partially_compliant: 'bg-warning-fg',
		non_compliant: 'bg-danger-fg',
		not_applicable: 'bg-text-muted',
		not_assessed: 'bg-border-input'
	};
</script>

<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import { formatPercent, formatScore } from '#lib/utils/format.ts';
	import type { Choice } from '#lib/types.ts';

	/** An audit's headline figures (§7.2–7.4) and its result distribution, every colour with a text label. */
	let {
		figures,
		results,
		withScore = true
	}: { figures: AuditFigures; results: Choice[]; withScore?: boolean } = $props();

	const RADIUS = 16;
	const CIRCUMFERENCE = 2 * Math.PI * RADIUS;
	const total = $derived(figures.assessable_count);
	const segments = $derived(
		results.map((r) => ({ ...r, count: figures.results[r.value] ?? 0 })).filter((r) => r.count > 0)
	);
</script>

<div class="flex flex-col gap-4 p-4">
	<dl class="grid grid-cols-1 gap-4 sm:grid-cols-3">
		<div>
			<dt class="text-sm font-medium text-text-muted">{m.metric_progress()}</dt>
			<dd class="flex items-center gap-3 font-heading text-2xl font-semibold text-text">
				<svg aria-hidden="true" viewBox="0 0 40 40" class="size-12 shrink-0 -rotate-90">
					<circle cx="20" cy="20" r={RADIUS} class="fill-none stroke-border" stroke-width="6" />
					<circle
						cx="20"
						cy="20"
						r={RADIUS}
						class="fill-none stroke-primary"
						stroke-width="6"
						stroke-dasharray="{(CIRCUMFERENCE * figures.progress) / 100} {CIRCUMFERENCE}"
					/>
				</svg>
				{formatPercent(figures.progress)}
			</dd>
		</div>
		<div>
			<dt class="text-sm font-medium text-text-muted">{m.metric_compliance()}</dt>
			<dd class="font-heading text-2xl font-semibold text-text">
				{formatPercent(figures.compliance_percentage)}
			</dd>
		</div>
		{#if withScore}
			<div>
				<dt class="text-sm font-medium text-text-muted">{m.metric_score()}</dt>
				<dd class="font-heading text-2xl font-semibold text-text">{formatScore(figures.score)}</dd>
			</div>
		{/if}
	</dl>

	<div>
		<h3 class="mb-2 text-sm font-semibold text-text">
			{m.metric_distribution({ count: total })}
		</h3>
		{#if total > 0}
			<div aria-hidden="true" class="flex h-3 overflow-hidden rounded-sm bg-page">
				{#each segments as segment (segment.value)}
					<div
						class={FILL[segment.value] ?? FILL.not_assessed}
						style:width="{(100 * segment.count) / total}%"
					></div>
				{/each}
			</div>
		{/if}
		<ul class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-text">
			{#each results as result (result.value)}
				<li class="inline-flex items-center gap-2">
					<span aria-hidden="true" class="size-3 rounded-sm {FILL[result.value] ?? FILL.not_assessed}"></span>
					{result.label}: {figures.results[result.value] ?? 0}
				</li>
			{/each}
		</ul>
	</div>
</div>
