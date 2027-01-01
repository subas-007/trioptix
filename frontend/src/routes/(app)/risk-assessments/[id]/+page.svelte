<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { inSentence } from '#lib/utils/case.ts';
	import DetailView from '#lib/components/DetailView.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import InlineDrawer from '#lib/components/InlineDrawer.svelte';
	import ModelForm from '#lib/components/ModelForm.svelte';
	import AssessmentReviews from '#lib/components/reviews/AssessmentReviews.svelte';
	import ReviewVerdict from '#lib/components/reviews/ReviewVerdict.svelte';
	import { drawers, toggleDrawer } from '#lib/utils/drawers.svelte.ts';
	import RiskHeatmap from '#lib/components/RiskHeatmap.svelte';
	import RiskLevelChip from '#lib/components/RiskLevelChip.svelte';
	import { isDrawable } from '#lib/components/RiskMatrixGrid.svelte';
	import { getModel } from '#lib/utils/crud.ts';
	import { formatMoney } from '#lib/utils/fair.ts';
	import { formatValue } from '#lib/utils/format.ts';
	import type { RiskLevel } from '#lib/utils/risk.ts';
	import type { ApiObject, Ref } from '#lib/types.ts';

	/**
	 * Risk assessment (Spec §11.3 item 6): summary and actions, current and residual heatmaps whose
	 * cells filter the scenario list, then the scenarios.
	 */
	let { data, form } = $props();

	type Stage = 'current' | 'residual';
	let selected = $state<{ stage: Stage; probability: number; impact: number } | null>(null);
	const DRAWER = 'scenario-drawer';

	const scenarioDef = getModel('risk-scenarios')!;
	const locked = $derived(Boolean(data.obj.is_locked));
	const rights = $derived((data.obj.permissions ?? {}) as Record<string, boolean>);
	const actionError = $derived(form && 'actionError' in form ? String(form.actionError) : null);
	const matrix = $derived(data.matrix && isDrawable(data.matrix.definition) ? data.matrix : null);
	const col = (field: string) => scenarioDef.columns.find((c) => c.field === field)!;

	function heat(stage: Stage) {
		return (matrix?.cells ?? []).map((c) => ({
			probability: c.probability,
			impact: c.impact,
			count: c[stage].length
		}));
	}

	const cellIds = $derived.by(() => {
		if (!selected || !matrix) return null;
		const sel = selected;
		const cell = matrix.cells.find((c) => c.probability === sel.probability && c.impact === sel.impact);
		return new Set(cell?.[sel.stage] ?? []);
	});
	const shown = $derived((data.scenarios ?? []).filter((s) => !cellIds || cellIds.has(String(s.id))));

	function scaleName(axis: 'probability' | 'impact', id: number): string {
		return matrix?.definition[axis].find((s) => s.id === id)?.name ?? String(id);
	}
	function stageLabel(stage: Stage): string {
		return stage === 'current' ? m.f_current_level() : m.f_residual_level();
	}

	const saved = () => {
		return async ({ result, update }: { result: { type: string }; update: () => Promise<void> }) => {
			if (result.type === 'success') toast.success(m.updated());
			await update();
		};
	};
</script>

{#key data.obj.id}
	<DetailView urlModel="risk-assessments" obj={data.obj} choices={data.choices} schema={data.schema}>
		{#snippet actions()}
			{#if data.myReview}
				<ReviewVerdict
					reviewId={data.myReview.id}
					validateLabel={m.rv_validate_risk()}
					validateBody={m.rv_validate_body_risk()}
				/>
			{/if}
			<a class="btn-secondary" href="/fe-api/risk-assessments/{data.obj.id}/export/csv/" download>
				{m.export_csv()}
			</a>
			{#if data.canAdd && !locked}
				<button
					type="button"
					class="btn-secondary"
					aria-expanded={drawers.active === DRAWER}
					aria-controls={DRAWER}
					onclick={() => toggleDrawer(DRAWER)}
				>
					{m.add_model({ name: inSentence(m.model_riskscenario()) })}
				</button>
			{/if}
			{#if rights.lock}
				<form method="POST" action="?/lock" {@attach fromAction(enhance, () => saved)}>
					<button type="submit" class="btn-secondary">{m.ca_lock()}</button>
				</form>
			{/if}
			{#if rights.unlock}
				<form method="POST" action="?/unlock" {@attach fromAction(enhance, () => saved)}>
					<button type="submit" class="btn-secondary">{m.ca_unlock()}</button>
				</form>
			{/if}
		{/snippet}

		{#if locked}
			<p role="status" class="card px-4 py-3 text-sm text-text-muted">{m.ra_locked_notice()}</p>
		{/if}
		{#if actionError}
			<ErrorBanner messages={actionError} />
		{/if}

		<section aria-labelledby="heatmap-heading" class="card">
			<h2 id="heatmap-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
				{m.ra_heatmaps_title()}
			</h2>
			{#if !data.matrix}
				<div class="p-4">
					<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
				</div>
			{:else if !matrix}
				<p class="p-4 text-sm text-text-muted">{m.matrix_invalid()}</p>
			{:else}
				<div class="grid grid-cols-1 gap-6 p-4 xl:grid-cols-2">
					{#each ['current', 'residual'] as const as stage (stage)}
						<div class="min-w-0">
							<h3 class="mb-2 text-sm font-semibold text-text">{stageLabel(stage)}</h3>
							<RiskHeatmap
								definition={matrix.definition}
								cells={heat(stage)}
								caption={m.ra_heatmap_caption({ stage: stageLabel(stage) })}
								selected={selected?.stage === stage ? selected : null}
								onselect={(cell) => (selected = cell ? { stage, ...cell } : null)}
							/>
							{#if matrix.unrated[stage].length}
								<p class="mt-2 text-sm text-text-muted">
									{m.ra_unrated({ count: matrix.unrated[stage].length })}
								</p>
							{/if}
						</div>
					{/each}
				</div>
				<p class="border-t border-border px-4 py-3 text-sm text-text-muted">{m.ra_heatmap_note()}</p>
			{/if}
		</section>

		{#if data.fair && data.fair.quantified > 0}
			<section aria-labelledby="fair-heading" class="card">
				<h2 id="fair-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
					{m.fair_summary_title()}
				</h2>
				<div class="p-4">
					<p class="mb-4 text-sm text-text-muted">
						{m.fair_summary_body({ quantified: data.fair.quantified, scenarios: data.fair.scenarios })}
					</p>
					<dl class="grid grid-cols-1 gap-4 sm:grid-cols-2">
						<div>
							<dt class="text-sm font-medium text-text-muted">{m.fair_summary_current()}</dt>
							<dd class="font-heading text-2xl font-semibold text-text tabular-nums">
								{formatMoney(data.fair.current_ale, data.fair.currency)}
							</dd>
						</div>
						<div>
							<dt class="text-sm font-medium text-text-muted">{m.fair_summary_residual()}</dt>
							<dd class="font-heading text-2xl font-semibold text-text tabular-nums">
								{formatMoney(data.fair.residual_ale, data.fair.currency)}
							</dd>
						</div>
					</dl>
				</div>
			</section>
		{/if}

		<AssessmentReviews
			reviews={data.reviews}
			failed={data.reviewsFailed}
			states={data.reviewStates}
			hasReviewers={Boolean((data.obj.reviewers as Ref[] | undefined)?.length)}
			emptyBody={m.rv_empty_risk()}
		/>

		<section aria-labelledby="scenarios-heading" class="card min-w-0">
			<h2 id="scenarios-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
				{m.model_riskscenario_plural()}
			</h2>
			{#if data.createForm && !locked}
				<InlineDrawer id={DRAWER} title={m.add_model({ name: inSentence(m.model_riskscenario()) })}>
					{#snippet children({ close })}
						<ModelForm
							urlModel="risk-scenarios"
							mode="create"
							data={data.createForm!}
							action="?/create"
							choices={data.choices}
							refs={{ [String(data.obj.id)]: String(data.obj.name) }}
							schema={data.scenarioSchema}
							sticky
							oncancel={close}
							onsaved={(msg) => {
								close();
								toast.success(msg.text);
								if (msg.id) goto(`/risk-scenarios/${msg.id}`);
							}}
						/>
					{/snippet}
				</InlineDrawer>
			{/if}
			{#if selected}
				<ul
					class="flex flex-wrap items-center gap-2 border-b border-border p-4"
					aria-label={m.active_filters()}
				>
					<li
						class="inline-flex h-7 items-center gap-1 rounded-sm bg-primary-subtle px-2 text-sm text-primary-hover"
					>
						{m.ra_cell_filter({
							stage: stageLabel(selected.stage),
							probability: scaleName('probability', selected.probability),
							impact: scaleName('impact', selected.impact)
						})}
						<button
							type="button"
							class="inline-flex size-6 cursor-pointer items-center justify-center rounded-sm hover:bg-surface"
							aria-label="{m.remove()} {stageLabel(selected.stage)}"
							onclick={() => (selected = null)}
						>
							×
						</button>
					</li>
				</ul>
			{/if}
			{#if !data.scenarios}
				<div class="p-4">
					<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
				</div>
			{:else if data.scenarios.length === 0}
				<EmptyState
					title={m.empty_title({ name: m.model_riskscenario_plural().toLowerCase() })}
					body={m.ra_no_scenarios()}
				/>
			{:else if shown.length === 0}
				<EmptyState
					title={m.empty_title({ name: m.model_riskscenario_plural().toLowerCase() })}
					body={m.empty_filtered()}
				/>
			{:else}
				<div class="relative overflow-x-auto">
					<table class="w-full text-left text-sm">
						<thead class="border-b border-border bg-page text-text-muted">
							<tr>
								<th scope="col" class="h-10 px-4 font-medium">{m.f_ref_id()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.f_name()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.model_asset_plural()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.f_current_level()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.f_residual_level()}</th>
								<th scope="col" class="h-10 px-4 font-medium">{m.f_treatment()}</th>
							</tr>
						</thead>
						<tbody>
							{#each shown as scenario (scenario.id)}
								{@render scenarioRow(scenario, scenario.risk_levels as Record<Stage, RiskLevel | null>)}
							{/each}
						</tbody>
					</table>
				</div>
			{/if}
		</section>
	</DetailView>
{/key}

{#snippet scenarioRow(scenario: ApiObject, levels: Record<Stage, RiskLevel | null>)}
	<tr class="border-b border-border last:border-0 hover:bg-page">
		<td class="h-11 px-4 text-text">{scenario.ref_id || m.none()}</td>
		<td class="h-11 px-4">
			<a class="link font-medium" href="/risk-scenarios/{scenario.id}">{scenario.name}</a>
		</td>
		<td class="h-11 px-4 text-text">{formatValue(col('assets'), scenario.assets)}</td>
		<td class="h-11 px-4"><RiskLevelChip level={levels?.current} /></td>
		<td class="h-11 px-4"><RiskLevelChip level={levels?.residual} /></td>
		<td class="h-11 px-4 text-text">{formatValue(col('treatment'), scenario.treatment, data.choices)}</td>
	</tr>
{/snippet}
