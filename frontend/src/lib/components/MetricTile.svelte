<script lang="ts">
	import TrendingDown from '@lucide/svelte/icons/trending-down';
	import TrendingUp from '@lucide/svelte/icons/trending-up';
	import { m } from '#lib/paraglide/messages.js';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import { formatDay } from '#lib/utils/format.ts';
	import { formatMetric, isBetter, trendOf, type Metric } from '#lib/utils/metrics.ts';

	/**
	 * R3-5: one metric as a stat tile: its value now, its target and state, and the change since the
	 * start of its history (the full history is a chart on the metric's page).
	 */
	let { metric }: { metric: Metric } = $props();

	const STATE: Record<Metric['state'], { tone: string; label: () => string }> = {
		on_target: { tone: 'ok', label: () => m.mt_on_target() },
		off_target: { tone: 'failing', label: () => m.mt_off_target() },
		no_target: { tone: 'none', label: () => m.mt_no_target() },
		off: { tone: 'none', label: () => m.mt_module_off() }
	};
	const trend = $derived(trendOf(metric.history, metric.value));
	const better = $derived(trend ? isBetter(trend.delta, metric.direction) : null);
</script>

<a
	href="/metrics/{metric.id}"
	class="card flex flex-col gap-2 p-4 transition-colors hover:border-primary focus-visible:border-primary"
	data-testid="metric-tile"
>
	<span class="flex items-start justify-between gap-2">
		<span class="text-sm font-medium text-text">{metric.name}</span>
		<StatusBadge value={STATE[metric.state].tone} label={STATE[metric.state].label()} />
	</span>
	<span class="text-2xl font-semibold text-text tabular-nums">{formatMetric(metric.value, metric.unit)}</span>
	<span class="text-xs text-text-muted">
		{#if metric.target !== null}
			{metric.direction === 'higher'
				? m.mt_target_higher({ target: formatMetric(metric.target, metric.unit) })
				: m.mt_target_lower({ target: formatMetric(metric.target, metric.unit) })}
		{:else}
			{metric.folder.str}
		{/if}
	</span>
	{#if trend}
		<span class="flex items-center gap-1 text-xs text-text-muted">
			{#if trend.delta > 0}<TrendingUp
					aria-hidden="true"
					class="size-3.5"
				/>{:else if trend.delta < 0}<TrendingDown aria-hidden="true" class="size-3.5" />{/if}
			{m.mt_trend({
				delta: `${trend.delta > 0 ? '+' : ''}${formatMetric(trend.delta)}`,
				since: formatDay(trend.since)
			})}
			{#if better !== null}<span class="sr-only">{better ? m.mt_better() : m.mt_worse()}</span>{/if}
		</span>
	{/if}
</a>
