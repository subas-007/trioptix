<script lang="ts">
	import type { Component } from 'svelte';
	import Building from '@lucide/svelte/icons/building';
	import CalendarClock from '@lucide/svelte/icons/calendar-clock';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import FileSearch from '@lucide/svelte/icons/file-search';
	import ShieldAlert from '@lucide/svelte/icons/triangle-exclamation-point';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import CountBars from '#lib/components/CountBars.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import { formatDay } from '#lib/utils/format.ts';

	/**
	 * Third-party governance overview (release 2, request 6): the four KPIs, each a link to the list it
	 * counts; the vendors by tier; open findings by severity; and the renewals and reviews coming due.
	 */
	let { data } = $props();
	const o = $derived(data.overview);
	const label = (choices: { value: string; label: string }[], value: unknown) =>
		choices.find((c) => String(c.value) === String(value))?.label ?? String(value);
	const tierBars = $derived(
		(o?.tiers ?? []).map((t) => ({
			value: t.tier,
			label: label(data.tierChoices, t.tier),
			count: t.count,
			href: `/vendors?criticality=${t.tier}`
		}))
	);
	const severityBars = $derived(
		(o?.findings_by_severity ?? []).map((s) => ({
			value: String(s.severity),
			label: label(data.severityChoices, s.severity),
			count: s.count,
			href: `/vendor-findings?severity=${s.severity}&open=true`
		}))
	);
	const ALERT_TEXT = {
		review_overdue: (days: number) => m.tp_alert_review_overdue({ days: Math.abs(days) }),
		contract_expired: (days: number) => m.tp_alert_contract_expired({ days: Math.abs(days) }),
		finding_overdue: (days: number) => m.tp_alert_finding_overdue({ days: Math.abs(days) }),
		renewal: (days: number) => m.tp_alert_renewal({ days }),
		review_due: (days: number) => m.tp_alert_review_due({ days })
	};
	const ALERT_KIND = {
		review_overdue: () => m.tp_kind_review_overdue(),
		contract_expired: () => m.tp_kind_contract_expired(),
		finding_overdue: () => m.tp_kind_finding_overdue(),
		renewal: () => m.tp_kind_renewal(),
		review_due: () => m.tp_kind_review_due()
	};
	const URGENT = new Set(['review_overdue', 'contract_expired', 'finding_overdue']);
</script>

<div class="flex flex-col gap-6" data-tour="third-party">
	{#if !o}
		<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
	{:else}
		<section aria-labelledby="tp-kpi-heading">
			<h2 id="tp-kpi-heading" class="sr-only">{m.tp_kpis()}</h2>
			<ul class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
				{@render tile(m.tp_total_vendors(), o.kpis.total_vendors, '/vendors?status=active', Building)}
				{@render tile(m.tp_overdue_reviews(), o.kpis.overdue_reviews, '/vendors?overdue=true', CalendarClock)}
				{@render tile(m.tp_high_risk(), o.kpis.high_risk_vendors, '/vendors?high_risk=true', ShieldAlert)}
				{@render tile(m.tp_open_findings(), o.kpis.open_findings, '/vendor-findings?open=true', FileSearch)}
			</ul>
		</section>

		<div class="grid gap-6 lg:grid-cols-2">
			<section class="card" aria-labelledby="tp-tier-heading">
				<h2 id="tp-tier-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
					{m.tp_by_tier()}
				</h2>
				<div class="p-4">
					{#if o.kpis.total_vendors}
						<CountBars label={m.f_vendor_tier()} bars={tierBars} />
					{:else}
						<EmptyState title={m.tp_no_vendors()} body={m.tp_no_vendors_body()}>
							{#snippet action()}<a class="btn-primary" href="/vendors">{m.tp_go_vendors()}</a>{/snippet}
						</EmptyState>
					{/if}
				</div>
			</section>
			<section class="card" aria-labelledby="tp-sev-heading">
				<h2 id="tp-sev-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
					{m.tp_findings_by_severity()}
				</h2>
				<div class="p-4">
					{#if severityBars.length}
						<CountBars label={m.f_severity()} bars={severityBars} />
					{:else}
						<p class="text-sm text-text-muted">{m.tp_no_open_findings()}</p>
					{/if}
				</div>
			</section>
		</div>

		<section class="card" aria-labelledby="tp-alerts-heading">
			<h2 id="tp-alerts-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
				{m.tp_alerts()}
			</h2>
			{#if o.alerts.length}
				<ul class="divide-y divide-border">
					{#each o.alerts as a, i (i)}
						<li class="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
							<span
								class={[
									'inline-flex h-6 items-center rounded-sm border px-2 text-xs font-medium whitespace-nowrap',
									URGENT.has(a.kind)
										? 'border-danger-text/40 text-danger-text'
										: 'border-border text-text-muted'
								]}
							>
								{ALERT_KIND[a.kind]()}
							</span>
							<a class="link font-medium" href="/vendors/{a.vendor.id}">{a.vendor.str}</a>
							{#if a.object}
								<a class="link" href="/vendor-findings/{a.object.id}">{a.object.str}</a>
							{/if}
							<span class="text-text-muted">
								{a.days === null ? '' : ALERT_TEXT[a.kind](a.days)}
								{#if a.date}· {formatDay(a.date)}{/if}
							</span>
						</li>
					{/each}
				</ul>
			{:else}
				<p class="px-4 py-6 text-sm text-text-muted">{m.tp_no_alerts()}</p>
			{/if}
		</section>
	{/if}
</div>

{#snippet tile(label: string, count: number, href: string, Icon: Component)}
	<li>
		<a class="card group flex h-full items-start gap-3 p-4 transition-colors hover:border-primary" {href}>
			<span
				aria-hidden="true"
				class="flex size-9 shrink-0 items-center justify-center rounded-md bg-primary-subtle text-primary"
			>
				<Icon class="size-4.5" />
			</span>
			<span class="flex min-w-0 flex-1 flex-col gap-1">
				<span class="text-sm font-medium text-text-muted">{label}</span>
				<span class="font-heading text-2xl font-semibold text-text tabular-nums">{count}</span>
			</span>
			<ChevronRight
				aria-hidden="true"
				class="size-4 self-center text-text-muted transition-transform group-hover:translate-x-0.5"
			/>
		</a>
	</li>
{/snippet}
