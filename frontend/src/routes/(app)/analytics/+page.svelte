<script lang="ts">
	import type { Component } from 'svelte';
	import CalendarClock from '@lucide/svelte/icons/calendar-clock';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import AlarmClock from '@lucide/svelte/icons/alarm-clock';
	import FileClock from '@lucide/svelte/icons/file-clock';
	import FileX from '@lucide/svelte/icons/file-x';
	import ListChecks from '@lucide/svelte/icons/list-checks';
	import TriangleExclamationPoint from '@lucide/svelte/icons/triangle-exclamation-point';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import AuditMetrics from '#lib/components/AuditMetrics.svelte';
	import CountBars, { type CountBar } from '#lib/components/CountBars.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ExecutiveOverview from '#lib/components/charts/ExecutiveOverview.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import MetricTile from '#lib/components/MetricTile.svelte';
	import RiskHeatmap from '#lib/components/RiskHeatmap.svelte';
	import RiskLevelChip from '#lib/components/RiskLevelChip.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import { isDrawable } from '#lib/components/RiskMatrixGrid.svelte';
	import { holdsAnywhere } from '#lib/utils/crud.ts';
	import { useFieldHelp } from '#lib/utils/fieldHelpState.svelte.ts';
	import { formatPercent } from '#lib/utils/format.ts';
	import type { Choice } from '#lib/types.ts';

	/**
	 * Dashboard (Spec §11.3 item 1), in one reading order: what needs you, then where compliance,
	 * risk and controls stand, then the executive trends. Every figure is text; each count with a
	 * list behind it links to that list, filtered. It shows only what the user may see (LG-23).
	 */
	let { data } = $props();
	const can = (codename: string) => holdsAnywhere(data.user.permissions, codename);
	const canAddUser = $derived(can('add_user'));
	const sees = $derived({
		audits: can('view_complianceassessment'),
		risks: can('view_riskscenario'),
		controls: can('view_appliedcontrol'),
		evidence: can('view_evidence')
	});
	/** Empty states invite an action only from those who may take it (PRODUCT.md principle 2). */
	const mayStart = $derived({
		audit: can('add_complianceassessment'),
		risk: can('add_riskassessment')
	});
	const o = $derived(data.overview);
	/** Field help on: the terms the dashboard counts by are explained where they are counted. */
	const fieldHelp = useFieldHelp();
	function rangeHref(range: number): string {
		const url = new URL(page.url.href);
		url.searchParams.set('range', String(range));
		return `${url.pathname}${url.search}`;
	}

	function bars(
		counts: Record<string, number>,
		options: Choice[],
		href?: (value: string) => string
	): CountBar[] {
		const known = options.map((c) => ({ value: String(c.value), label: c.label }));
		for (const value of Object.keys(counts)) {
			if (!known.some((k) => k.value === value)) known.push({ value, label: value });
		}
		return known.map((k) => ({ ...k, count: counts[k.value] ?? 0, href: href?.(k.value) }));
	}

	const requirementFigures = $derived.by(() => {
		const results = o?.requirements.by_result ?? {};
		const total = Object.values(results).reduce((a, b) => a + b, 0);
		const assessed = total - (results.not_assessed ?? 0);
		const applicable = total - (results.not_applicable ?? 0);
		return {
			assessable_count: total,
			progress: total ? Math.round((100 * assessed) / total) : 0,
			results,
			compliance_percentage: applicable ? Math.round((100 * (results.compliant ?? 0)) / applicable) : null,
			score: null
		};
	});
	const auditStatus = (value: string) =>
		data.choices.auditStatus.find((c) => c.value === value)?.label ?? value;

	/** A list filtered to one value (the chosen domain comes with its cookie, as for the tiles). */
	function listHref(path: string, field: string, value: string): string {
		return `${path}?${new URLSearchParams({ [field]: value })}`;
	}

	/** A heatmap cell opens the scenarios it counts, in that matrix. */
	function cellHref(matrix: string, cell: { probability: number; impact: number }, name: string): string {
		const query = new URLSearchParams({
			cell: `${matrix}:${cell.probability}:${cell.impact}`,
			cell_name: name
		});
		return `/risk-scenarios?${query}`;
	}

	/** A tile's colour by its kind of news, shown only while there is something to see. These are
	 * status colours (overdue, expiring, waiting): the severity scale stays for risk levels, and a
	 * risk above its tolerance is news, not a level (release 2; DESIGN.md "Status Is Not Risk"). */
	type Tone = 'danger' | 'warning' | 'info';
	const TONES: Record<Tone, string> = {
		danger: 'bg-danger-bg text-danger-fg',
		warning: 'bg-warning-bg text-warning-fg',
		info: 'bg-info-bg text-info-fg'
	};
	/** On a phone the icon is hidden: a dot in the same tone keeps the hint. */
	const DOTS: Record<Tone, string> = {
		danger: 'bg-danger-fg',
		warning: 'bg-warning-fg',
		info: 'bg-info-fg'
	};
	interface Tile {
		label: string;
		count: number;
		href: string;
		tone: Tone;
		icon: Component;
		shown: boolean;
	}
	/** The tiles the user may see; their own open assignments first while there are any, so the
	 * people who answer requirements start with their work (PRODUCT.md: no role comes first). */
	const tiles = $derived.by((): Tile[] => {
		if (!o) return [];
		const mine: Tile = {
			label: m.dashboard_my_assignments(),
			count: o.assignments.mine.count,
			href: '/my-assignments',
			tone: 'info',
			icon: ListChecks,
			shown: true
		};
		const rest: Tile[] = [
			{
				label: m.dashboard_overdue_controls(),
				count: o.controls.overdue.count,
				href: '/applied-controls?overdue=true',
				tone: 'danger',
				icon: AlarmClock,
				shown: sees.controls
			},
			{
				label: m.dashboard_high_risks(),
				count: o.risks.high.count,
				href: '/risk-scenarios?high=true',
				tone: 'danger',
				icon: TriangleExclamationPoint,
				shown: sees.risks
			},
			{
				label: m.dashboard_expired_evidence(),
				count: o.evidences.expired,
				href: '/evidences?expired=true',
				tone: 'danger',
				icon: FileX,
				shown: sees.evidence
			},
			{
				label: m.dashboard_expiring_evidence(),
				count: o.evidences.expiring_30d,
				href: '/evidences?expiring=true',
				tone: 'warning',
				icon: FileClock,
				shown: sees.evidence
			},
			{
				label: m.dashboard_upcoming_controls(),
				count: o.controls.upcoming.count,
				href: '/applied-controls?upcoming=true',
				tone: 'warning',
				icon: CalendarClock,
				shown: sees.controls
			}
		];
		const ordered = mine.count > 0 ? [mine, ...rest] : [...rest, mine];
		return ordered.filter((t) => t.shown);
	});
	/** Tiles are for news: what is at zero leaves the grid for one quiet line, still linked. */
	const news = $derived(tiles.filter((t) => t.count > 0));
	const quiet = $derived(tiles.filter((t) => t.count === 0));
</script>

<div class="flex flex-col gap-6">
	<section aria-labelledby="welcome-heading">
		<h2 id="welcome-heading" class="text-xl font-semibold text-text">
			{m.dashboard_welcome({ name: data.user.first_name || data.user.email })}
		</h2>
		<p class="mt-1 text-sm text-text-muted">
			{o?.folder ? m.dashboard_scope_domain({ name: o.folder.str }) : m.dashboard_scope_all()}
		</p>
	</section>

	{#if canAddUser && data.welcome}
		<section aria-labelledby="next-step" class="card border-primary p-6">
			<h2 id="next-step" class="text-base font-semibold text-text">{m.next_step_title()}</h2>
			<p class="mt-1 text-sm text-text-muted">{m.next_step_body()}</p>
			<a class="btn-primary mt-4" href="/users">{m.next_step_action()}</a>
		</section>
	{/if}

	{#if !o}
		<ErrorBanner messages={m.dashboard_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
	{:else}
		<section aria-labelledby="attention-heading">
			<h2 id="attention-heading" class="mb-3 text-base font-semibold text-text">{m.dashboard_attention()}</h2>
			{#if news.length}
				<ul class="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-3 2xl:grid-cols-6">
					{#each news as t (t.href)}
						{@render tile(t)}
					{/each}
				</ul>
			{:else}
				<p class="text-sm text-text">{m.dashboard_nothing_needs_you()}</p>
			{/if}
			{#if quiet.length}
				<div class="mt-3 flex flex-wrap items-baseline gap-x-4 gap-y-1 text-sm text-text-muted">
					<span>{m.dashboard_at_zero()}</span>
					<ul class="contents">
						{#each quiet as t (t.href)}
							<li>
								<a class="link text-text-muted" href={t.href}>
									{t.label} <span class="tabular-nums">{t.count}</span>
								</a>
							</li>
						{/each}
					</ul>
				</div>
			{/if}
		</section>

		{#if data.metricsFailed}
			<ErrorBanner
				messages={m.dashboard_metrics_failed()}
				onretry={() => goto(page.url.href, { refreshAll: true })}
			/>
		{:else if data.metrics.length}
			<section aria-labelledby="metrics-heading">
				<div class="mb-3 flex items-center gap-3">
					<h2 id="metrics-heading" class="flex-1 text-base font-semibold text-text">{m.nav_metrics()}</h2>
					<a class="link text-sm" href="/metrics">{m.mt_all()}</a>
				</div>
				<ul class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
					{#each data.metrics as metric (metric.id)}
						<li class="flex flex-col [&>a]:flex-1"><MetricTile {metric} /></li>
					{/each}
				</ul>
			</section>
		{/if}

		{#if sees.audits}
			<div class="grid grid-cols-1 gap-6 xl:grid-cols-2">
				<section aria-labelledby="requirements-heading" class="card">
					<div class="flex items-center gap-2 border-b border-border px-4 py-3">
						<h2 id="requirements-heading" class="flex-1 text-base font-semibold text-text">
							{m.dashboard_requirements()}
						</h2>
						{#if o.audits.count}
							<a class="link text-sm" href="/compliance-assessments">{m.dashboard_view_audits()}</a>
						{/if}
					</div>
					{#if requirementFigures.assessable_count === 0}
						<EmptyState
							title={m.empty_title({ name: m.dashboard_requirements().toLowerCase() })}
							body={m.dashboard_no_requirements()}
							level={3}
						/>
					{:else}
						<AuditMetrics figures={requirementFigures} results={data.choices.results} withScore={false} />
					{/if}
				</section>

				<section aria-labelledby="audits-heading" class="card min-w-0">
					<div class="flex items-center gap-2 border-b border-border px-4 py-3">
						<h2 id="audits-heading" class="flex-1 text-base font-semibold text-text">
							{m.model_complianceassessment_plural()}
						</h2>
						{#if o.audits.count}
							<a class="link text-sm" href="/compliance-assessments">
								{m.dashboard_view_all({ count: o.audits.count })}
							</a>
						{/if}
					</div>
					{#if o.audits.count === 0}
						<EmptyState
							title={m.empty_title({ name: m.model_complianceassessment_plural().toLowerCase() })}
							body={mayStart.audit ? m.dashboard_no_audits() : m.dashboard_no_audits_seen()}
							level={3}
						/>
					{:else}
						<div class="flex flex-col gap-4 p-4">
							<p class="text-sm text-text">
								{m.dashboard_avg_progress({ value: formatPercent(o.audits.avg_progress) })}
							</p>
							<CountBars
								label={m.f_status()}
								bars={bars(o.audits.by_status, data.choices.auditStatus, (v) =>
									listHref('/compliance-assessments', 'status', v)
								)}
								hideZero
							/>
						</div>
						<!-- ≥ 640 px a table; on a phone each audit is a block, so no column is cut off. -->
						<div class="relative hidden overflow-x-auto border-t border-border sm:block">
							<table class="w-full text-left text-sm">
								<caption class="sr-only">{m.dashboard_recent_audits()}</caption>
								<thead class="border-b border-border bg-page text-text-muted">
									<tr>
										<th scope="col" class="h-10 px-4 font-medium">{m.f_name()}</th>
										<th scope="col" class="h-10 px-4 font-medium">{m.f_status()}</th>
										<th scope="col" class="h-10 px-4 text-right font-medium">{m.metric_progress()}</th>
										<th scope="col" class="h-10 px-4 text-right font-medium">{m.metric_compliance()}</th>
									</tr>
								</thead>
								<tbody>
									{#each o.audits.top as audit (audit.id)}
										<tr class="border-b border-border last:border-0 hover:bg-page">
											<td class="h-11 px-4">
												<a class="link font-medium" href="/compliance-assessments/{audit.id}">{audit.name}</a>
											</td>
											<td class="h-11 px-4">
												<StatusBadge value={audit.status} label={auditStatus(audit.status)} />
											</td>
											<td class="h-11 px-4 text-right text-text tabular-nums">
												{formatPercent(audit.progress)}
											</td>
											<td class="h-11 px-4 text-right text-text tabular-nums">
												{formatPercent(audit.compliance_percentage)}
											</td>
										</tr>
									{/each}
								</tbody>
							</table>
						</div>
						<ul class="border-t border-border sm:hidden" aria-label={m.dashboard_recent_audits()}>
							{#each o.audits.top as audit (audit.id)}
								<li class="flex flex-col items-start gap-1.5 border-b border-border px-4 py-3 last:border-0">
									<a class="link font-medium" href="/compliance-assessments/{audit.id}">{audit.name}</a>
									<StatusBadge value={audit.status} label={auditStatus(audit.status)} />
									<p class="text-sm text-text-muted">
										{m.metric_progress()}
										<span class="text-text tabular-nums">{formatPercent(audit.progress)}</span>
										· {m.metric_compliance()}
										<span class="text-text tabular-nums">{formatPercent(audit.compliance_percentage)}</span>
									</p>
								</li>
							{/each}
						</ul>
					{/if}
				</section>
			</div>
		{/if}

		{#if sees.risks || sees.controls}
			<div class="grid grid-cols-1 gap-6 xl:grid-cols-2">
				{#if sees.risks}
					<section aria-labelledby="risk-heading" class="card min-w-0">
						<div class="flex items-center gap-2 border-b border-border px-4 py-3">
							<h2 id="risk-heading" class="flex-1 text-base font-semibold text-text">
								{m.dashboard_risk_levels()}
							</h2>
							{#if o.risks.count}
								<a class="link text-sm" href="/risk-scenarios">
									{m.dashboard_view_all({ count: o.risks.count })}
								</a>
							{/if}
						</div>
						{#if o.risks.count === 0}
							<EmptyState
								title={m.empty_title({ name: m.model_riskscenario_plural().toLowerCase() })}
								body={mayStart.risk ? m.dashboard_no_risks() : m.dashboard_no_risks_seen()}
								level={3}
							/>
						{:else}
							<div class="flex flex-col gap-6 p-4">
								{#each o.risks.by_current_level as block (block.risk_matrix.id)}
									{#if isDrawable(block.definition)}
										<div class="min-w-0">
											<RiskHeatmap
												definition={block.definition}
												cells={block.cells}
												caption={m.dashboard_heatmap_caption({ matrix: block.risk_matrix.str })}
												hrefFor={(cell, name) => cellHref(block.risk_matrix.id, cell, name)}
											/>
											{#if block.unrated}
												<p class="mt-2 text-sm text-text-muted">{m.ra_unrated({ count: block.unrated })}</p>
											{/if}
										</div>
									{/if}
								{/each}
								<p class="text-sm text-text-muted">{m.ra_heatmap_note()}</p>
							</div>
						{/if}
					</section>
				{/if}

				<div class="flex min-w-0 flex-col gap-6">
					{#if sees.risks}
						<!-- The risks behind the tile, by name and level (UAT-RPT-06), and how risks are treated. -->
						<section aria-labelledby="high-heading" class="card min-w-0">
							<div class="flex items-center gap-2 border-b border-border px-4 py-3">
								<h2 id="high-heading" class="flex-1 text-base font-semibold text-text">
									{m.dashboard_high_risks()}
								</h2>
								{#if o.risks.high.count}
									<a class="link text-sm" href="/risk-scenarios?high=true">
										{m.dashboard_view_all({ count: o.risks.high.count })}
									</a>
								{/if}
							</div>
							{#if fieldHelp.on}
								<p class="border-b border-border bg-page px-4 py-2 text-sm text-text-muted">
									{m.dashboard_tolerance_help()}
								</p>
							{/if}
							{#if o.risks.high.count === 0}
								<EmptyState title={m.dashboard_none_above()} body={m.dashboard_no_high_risks()} level={3} />
							{:else}
								<ul>
									{#each o.risks.high.items as item (item.id)}
										<li
											class="flex flex-wrap items-center gap-3 border-b border-border px-4 py-3 last:border-0"
										>
											<span class="flex w-24 shrink-0"><RiskLevelChip level={item.current_level} /></span>
											<div class="min-w-0 flex-1">
												<a class="link font-medium" href="/risk-scenarios/{item.id}">
													{[item.ref_id, item.name].filter(Boolean).join(' ')}
												</a>
												<p class="text-sm text-text-muted">{item.risk_assessment.str}</p>
											</div>
										</li>
									{/each}
								</ul>
							{/if}
							{#if o.risks.count}
								<div class="border-t border-border p-4">
									<h3 class="mb-3 text-sm font-semibold text-text">{m.dashboard_treatment()}</h3>
									<CountBars
										label={m.dashboard_by_treatment()}
										bars={bars(o.risks.by_treatment, data.choices.treatment, (v) =>
											listHref('/risk-scenarios', 'treatment', v)
										)}
										hideZero
									/>
								</div>
							{/if}
						</section>
					{/if}
					{#if sees.controls}
						<section aria-labelledby="controls-heading" class="card">
							<div class="flex items-center gap-2 border-b border-border px-4 py-3">
								<h2 id="controls-heading" class="flex-1 text-base font-semibold text-text">
									{m.model_appliedcontrol_plural()}
								</h2>
								<a class="link text-sm" href="/applied-controls">{m.dashboard_view_list()}</a>
							</div>
							<div class="p-4">
								<CountBars
									label={m.f_status()}
									bars={bars(o.controls.by_status, data.choices.controlStatus, (v) =>
										listHref('/applied-controls', 'status', v)
									)}
									hideZero
								/>
							</div>
						</section>
					{/if}
				</div>
			</div>
		{/if}

		{#if data.executive}
			<ExecutiveOverview
				data={data.executive}
				range={data.range}
				hrefFor={rangeHref}
				canStart={mayStart.risk}
			/>
		{:else if data.execFailed}
			<ErrorBanner
				messages={m.dashboard_exec_failed()}
				onretry={() => goto(page.url.href, { refreshAll: true })}
			/>
		{/if}
	{/if}
</div>

{#snippet tile(t: Tile)}
	<!-- The colour is a hint; the label and the number say it all (NFR-A11Y-02). -->
	<li>
		<a
			class="card group flex h-full items-start gap-3 p-3 transition-colors hover:border-primary sm:p-4"
			href={t.href}
		>
			<span
				aria-hidden="true"
				class="hidden size-9 shrink-0 items-center justify-center rounded-md sm:flex {TONES[t.tone]}"
			>
				<t.icon class="size-4.5" />
			</span>
			<span class="flex min-w-0 flex-1 flex-col gap-1">
				<span class="flex items-baseline gap-2 text-sm font-medium text-text-muted">
					<span aria-hidden="true" class="size-2 shrink-0 rounded-full sm:hidden {DOTS[t.tone]}"></span>
					{t.label}
				</span>
				<span class="font-heading text-2xl font-semibold text-text tabular-nums">{t.count}</span>
			</span>
			<ChevronRight
				aria-hidden="true"
				class="hidden size-4 shrink-0 self-center text-text-muted transition-transform group-hover:translate-x-0.5 sm:block"
			/>
		</a>
	</li>
{/snippet}
