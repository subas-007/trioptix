<script lang="ts">
	import { navigating } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import { formatDay, formatPercent } from '#lib/utils/format.ts';
	import {
		RANGES,
		SEVERITIES,
		TIERS,
		agingOption,
		isEmpty,
		patchOption,
		tierOption,
		trendOption,
		type AgeBand,
		type Executive,
		type Range,
		type SeverityName,
		type Tier
	} from '#lib/utils/executive.ts';
	import ChartPanel from './ChartPanel.svelte';
	import EChart from './EChart.svelte';

	/**
	 * Executive overview (release 2, request 7): risk trend, vulnerability aging, patch compliance and
	 * vendor tiers, over what the user may view in the domain picked at the top. A chart the user
	 * has no access to is left out; one with nothing to draw says so. The range belongs to the risk
	 * trend alone (the other charts are today's snapshot), so it sits in that chart's card.
	 */
	let {
		data,
		range,
		hrefFor,
		canStart = true
	}: {
		data: Executive;
		range: Range;
		hrefFor: (range: Range) => string;
		/** Whether the user may add a risk assessment: the empty trend only invites those who can. */
		canStart?: boolean;
	} = $props();
	/** A new range reloads the page's data: the trend dims until it arrives. */
	const reloading = $derived(
		Boolean(
			navigating.to &&
			navigating.to.url.pathname === navigating.from?.url.pathname &&
			navigating.to.url.searchParams.has('range')
		)
	);

	const RANGE_LABEL: Record<Range, () => string> = {
		30: m.exec_range_30,
		90: m.exec_range_90,
		180: m.exec_range_180,
		365: m.exec_range_365
	};
	const BAND_LABEL: Record<AgeBand, () => string> = {
		'0_30': m.exec_age_0_30,
		'31_60': m.exec_age_31_60,
		'61_90': m.exec_age_61_90,
		over_90: m.exec_age_over_90
	};
	const SEV_LABEL: Record<SeverityName, () => string> = {
		critical: m.exec_sev_critical,
		high: m.exec_sev_high,
		medium: m.exec_sev_medium,
		low: m.exec_sev_low
	};
	const TIER_LABEL: Record<Tier, () => string> = SEV_LABEL;

	const trendLabels = {
		high: m.exec_trend_high(),
		other: m.exec_trend_other(),
		unrated: m.exec_trend_unrated()
	};
	const patchLabels = {
		deployed: m.exec_patch_deployed(),
		overdue: m.exec_patch_overdue(),
		pending: m.exec_patch_pending(),
		compliance: m.exec_patch_compliance()
	};
	const trend = $derived(data.risk_trend);
	const aging = $derived(data.vulnerability_aging);
	const patches = $derived(data.patch_compliance);
	const tiers = $derived(data.vendor_tiers);
	const last = $derived(trend?.points.at(-1));
	const shown = $derived([trend, aging, patches, tiers].filter((b) => b !== null).length);
</script>

{#if shown}
	<section aria-labelledby="executive-heading" data-tour="dashboard-charts">
		<div class="mb-4">
			<h2 id="executive-heading" class="text-base font-semibold text-text">{m.exec_title()}</h2>
			<p class="mt-1 text-sm text-text-muted">{m.exec_hint()}</p>
		</div>

		<div class="grid grid-cols-1 gap-6 xl:grid-cols-2">
			{#if trend}
				<ChartPanel
					id="exec-trend"
					title={m.exec_trend_title()}
					description={m.exec_trend_body({ range: RANGE_LABEL[range]() })}
					empty={isEmpty(trend)}
					emptyText={canStart ? m.exec_trend_empty() : m.exec_trend_empty_seen()}
					busy={reloading}
				>
					{#snippet actions()}
						<nav
							aria-label={m.exec_range_label()}
							class="inline-flex flex-wrap rounded-md border border-border-input bg-surface p-0.5"
						>
							{#each RANGES as r (r)}
								<a
									href={hrefFor(r)}
									data-sveltekit-reset="false"
									aria-current={r === range ? 'true' : undefined}
									class="flex h-8 items-center rounded-sm px-3 text-sm font-medium {r === range
										? 'bg-primary-subtle text-primary-hover'
										: 'text-text-muted hover:text-text'}"
								>
									{RANGE_LABEL[r]()}
								</a>
							{/each}
						</nav>
					{/snippet}
					{#snippet chart()}
						<EChart
							label={m.exec_trend_alt({
								high: last?.high ?? 0,
								total: last?.scenarios ?? 0,
								range: RANGE_LABEL[range]()
							})}
							option={(t) => trendOption(trend.points, trendLabels, t)}
						/>
					{/snippet}
					{#snippet table()}
						<table class="w-full text-sm">
							<thead class="text-left text-text-muted">
								<tr>
									<th scope="col" class="py-2 pr-4 font-medium">{m.exec_date()}</th>
									<th scope="col" class="py-2 pr-4 text-right font-medium">{trendLabels.high}</th>
									<th scope="col" class="py-2 pr-4 text-right font-medium">{trendLabels.other}</th>
									<th scope="col" class="py-2 text-right font-medium">{trendLabels.unrated}</th>
								</tr>
							</thead>
							<tbody>
								<!-- one row a week, and today: the table is the summary, not every point -->
								{#each trend.points.filter((_, i, all) => i === all.length - 1 || (all.length - 1 - i) % 7 === 0) as p (p.date)}
									<tr class="border-t border-border">
										<td class="py-2 pr-4">{formatDay(p.date)}</td>
										<td class="py-2 pr-4 text-right tabular-nums">{p.high}</td>
										<td class="py-2 pr-4 text-right tabular-nums">{p.rated - p.high}</td>
										<td class="py-2 text-right tabular-nums">{p.scenarios - p.rated}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					{/snippet}
				</ChartPanel>
			{/if}

			{#if aging}
				<ChartPanel
					id="exec-aging"
					title={m.exec_aging_title()}
					description={m.exec_aging_body()}
					empty={isEmpty(aging)}
					emptyText={m.exec_aging_empty()}
				>
					{#snippet chart()}
						<EChart
							label={m.exec_aging_alt({ count: aging.total })}
							option={(t) =>
								agingOption(
									aging.bands,
									(b) => BAND_LABEL[b](),
									(s) => SEV_LABEL[s](),
									t
								)}
						/>
					{/snippet}
					{#snippet table()}
						<table class="w-full text-sm">
							<thead class="text-left text-text-muted">
								<tr>
									<th scope="col" class="py-2 pr-4 font-medium">{m.exec_age()}</th>
									{#each SEVERITIES as s (s.key)}
										<th scope="col" class="py-2 pr-4 text-right font-medium">{SEV_LABEL[s.name]()}</th>
									{/each}
								</tr>
							</thead>
							<tbody>
								{#each aging.bands as b (b.band)}
									<tr class="border-t border-border">
										<td class="py-2 pr-4">{BAND_LABEL[b.band]()}</td>
										{#each SEVERITIES as s (s.key)}
											<td class="py-2 pr-4 text-right tabular-nums">{b.by_severity[s.key] ?? 0}</td>
										{/each}
									</tr>
								{/each}
							</tbody>
						</table>
					{/snippet}
					{#snippet footer()}
						<a class="link" href="/vulnerabilities">{m.exec_aging_link({ count: aging.total })}</a>
					{/snippet}
				</ChartPanel>
			{/if}

			{#if patches}
				<ChartPanel
					id="exec-patches"
					title={m.exec_patch_title()}
					description={m.exec_patch_body()}
					empty={isEmpty(patches)}
					emptyText={m.exec_patch_empty()}
				>
					{#snippet chart()}
						<EChart
							label={m.exec_patch_alt({
								percent: formatPercent(patches.compliance),
								deployed: patches.deployed,
								total: patches.total,
								overdue: patches.overdue
							})}
							option={(t) => patchOption(patches, patchLabels, formatPercent(patches.compliance), t)}
						/>
					{/snippet}
					{#snippet table()}
						<table class="w-full text-sm">
							<tbody>
								{#each [[patchLabels.deployed, patches.deployed], [patchLabels.overdue, patches.overdue], [patchLabels.pending, patches.pending]] as [name, count] (name)}
									<tr class="border-t border-border first:border-t-0">
										<th scope="row" class="py-2 pr-4 text-left font-normal">{name}</th>
										<td class="py-2 text-right tabular-nums">{count}</td>
									</tr>
								{/each}
								<tr class="border-t border-border font-medium">
									<th scope="row" class="py-2 pr-4 text-left">{patchLabels.compliance}</th>
									<td class="py-2 text-right tabular-nums">{formatPercent(patches.compliance)}</td>
								</tr>
							</tbody>
						</table>
					{/snippet}
					{#snippet footer()}
						<a class="link" href="/patches">{m.exec_patch_link({ count: patches.total })}</a>
					{/snippet}
				</ChartPanel>
			{/if}

			{#if tiers}
				<ChartPanel
					id="exec-tiers"
					title={m.exec_tier_title()}
					description={m.exec_tier_body()}
					empty={isEmpty(tiers)}
					emptyText={m.exec_tier_empty()}
				>
					{#snippet chart()}
						<EChart
							label={m.exec_tier_alt({
								count: tiers.total,
								critical: tiers.by_tier.critical ?? 0,
								high: tiers.by_tier.high ?? 0
							})}
							option={(t) => tierOption(tiers.by_tier, (tier) => TIER_LABEL[tier](), m.exec_vendors(), t)}
						/>
					{/snippet}
					{#snippet table()}
						<table class="w-full text-sm">
							<tbody>
								{#each TIERS as tier (tier)}
									<tr class="border-t border-border first:border-t-0">
										<th scope="row" class="py-2 pr-4 text-left font-normal">{TIER_LABEL[tier]()}</th>
										<td class="py-2 text-right tabular-nums">{tiers.by_tier[tier] ?? 0}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					{/snippet}
					{#snippet footer()}
						<a class="link" href="/third-party">{m.exec_tier_link()}</a>
					{/snippet}
				</ChartPanel>
			{/if}
		</div>
	</section>
{/if}
