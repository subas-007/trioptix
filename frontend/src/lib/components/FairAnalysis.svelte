<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { get } from 'svelte/store';
	import { superForm, type SuperValidated } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { closeDrawer, drawers, toggleDrawer } from '#lib/utils/drawers.svelte.ts';
	import {
		exceedanceOption,
		exceedanceRows,
		fairSchema,
		fairValues,
		formatMoney,
		type FairAnalysis,
		type FairForm,
		type FairMessage,
		type FairStage
	} from '#lib/utils/fair.ts';
	import { formatPercent } from '#lib/utils/format.ts';
	import ChartPanel from './charts/ChartPanel.svelte';
	import EChart from './charts/EChart.svelte';
	import ErrorBanner from './ErrorBanner.svelte';
	import Checkbox from './fields/Checkbox.svelte';
	import SegmentedControl from './fields/SegmentedControl.svelte';
	import TextField from './fields/TextField.svelte';
	import InlineDrawer from './InlineDrawer.svelte';
	import ConfirmModal from './Modals/ConfirmModal.svelte';

	/**
	 * FAIR analysis of one scenario (release 3): the expected annual loss and the loss exceedance
	 * curve, from ranges a person estimates for the current and, optionally, the residual risk.
	 * Its own form beside the scenario form (forms do not nest); the API runs the simulation.
	 */
	let {
		scenarioId,
		analysis: initial,
		currency,
		data,
		canChange
	}: {
		scenarioId: string;
		analysis: FairAnalysis | null;
		/** The workspace currency, for the hints before any analysis exists. */
		currency: string;
		data: SuperValidated<FairForm, FairMessage>;
		canChange: boolean;
	} = $props();

	const DRAWER = 'fair-drawer';
	// svelte-ignore state_referenced_locally
	let analysis = $state<FairAnalysis | null>(initial);
	let removeOpen = $state(false);
	let removing = $state(false);
	let removeError = $state<string | null>(null);

	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting, reset, validateForm } = superForm(data, {
		id: 'fair',
		dataType: 'json',
		validators: zod4Client(fairSchema),
		resetForm: false,
		// The scenario form above may hold unsaved changes: keep them.
		invalidateAll: false,
		// P1-4: `novalidate` (no browser bubbles) also turns off superforms' own check on submit, so
		// check here: a range error never leaves the browser.
		async onSubmit({ cancel }) {
			if (!(await validateForm({ update: true, focusOnError: true })).valid) cancel();
		},
		// P1-4: a refusal that comes back slowly must not undo what was typed while it was on its way.
		onUpdate({ form: f }) {
			if (!f.valid) f.data = structuredClone(get(form));
		},
		onUpdated({ form: f }) {
			const msg = f.message as FairMessage | undefined;
			if (f.valid && msg?.type === 'success') {
				analysis = msg.fair ?? null;
				toast.success(msg.text);
				closeDrawer(DRAWER);
			}
		}
	});

	const current = $derived(analysis?.current.results);
	const residual = $derived(analysis?.residual?.results);
	const money = (value: number) => formatMoney(value, analysis?.currency ?? currency);
	const unit = $derived((analysis?.currency ?? currency) || m.none());
	const modes = [
		{ value: 'lef', label: m.fair_mode_lef() },
		{ value: 'tef', label: m.fair_mode_tef() }
	];
	const STAGE_LABEL: Record<FairStage, () => string> = {
		current: () => m.rs_current(),
		residual: () => m.rs_residual()
	};
	const stagesShown = $derived<FairStage[]>($form.with_residual ? ['current', 'residual'] : ['current']);
	const rangeError = (stage: FairStage, key: string): string[] | undefined =>
		(($errors[stage] as Record<string, { min?: string[] }> | undefined)?.[key]?.min ?? undefined) as
			string[] | undefined;

	function openForm() {
		if (drawers.active !== DRAWER) reset({ data: fairValues(analysis), keepMessage: false });
		toggleDrawer(DRAWER);
	}

	async function remove() {
		removing = true;
		removeError = null;
		const res = await fetch(`/fe-api/risk-scenarios/${scenarioId}/fair/`, { method: 'DELETE' });
		removing = false;
		if (res.ok) {
			analysis = null;
			removeOpen = false;
			closeDrawer(DRAWER);
			toast.success(m.fair_removed());
		} else {
			removeError = res.status === 403 ? m.error_403_body() : m.non_field_error();
		}
	}

	type RangeKey =
		'lef' | 'tef' | 'vulnerability' | 'primary_loss' | 'secondary_probability' | 'secondary_loss';
	const PARTS = [
		{ key: 'min', label: () => m.fair_min() },
		{ key: 'likely', label: () => m.fair_likely() },
		{ key: 'max', label: () => m.fair_max() }
	] as const;
</script>

{#snippet rangeField(stage: FairStage, key: RangeKey, label: string, hint?: string)}
	<fieldset class="flex flex-col gap-2">
		<legend class="text-sm font-medium text-text">{label}</legend>
		{#if hint}<p class="text-sm text-text-muted">{hint}</p>{/if}
		<div class="grid grid-cols-1 gap-4 sm:grid-cols-3">
			{#each PARTS as part (part.key)}
				<TextField
					name="{stage}-{key}-{part.key}"
					label={part.label()}
					inputmode="decimal"
					autocomplete="off"
					required
					bind:value={$form[stage][key][part.key]}
					errors={part.key === 'min' ? rangeError(stage, key) : undefined}
				/>
			{/each}
		</div>
	</fieldset>
{/snippet}

<section aria-labelledby="fair-heading" class="card p-6">
	<div class="flex flex-wrap items-start justify-between gap-4">
		<div class="min-w-0 flex-1">
			<h2 id="fair-heading" class="text-base font-semibold text-text">{m.fair_title()}</h2>
			<p class="mt-1 text-sm text-text-muted">{m.fair_hint()}</p>
		</div>
		{#if canChange}
			<div class="flex flex-wrap gap-2">
				<button
					type="button"
					class="btn-secondary"
					aria-expanded={drawers.active === DRAWER}
					aria-controls={DRAWER}
					onclick={openForm}
				>
					{analysis ? m.fair_edit() : m.fair_add()}
				</button>
				{#if analysis}
					<button type="button" class="btn-ghost" onclick={() => (removeOpen = true)}>
						{m.fair_remove()}
					</button>
				{/if}
			</div>
		{/if}
	</div>

	{#if canChange}
		<InlineDrawer id={DRAWER} class="mt-4" title={analysis ? m.fair_edit() : m.fair_add()}>
			{#snippet children({ close })}
				<form
					method="POST"
					action="?/fair"
					novalidate
					class="flex flex-col gap-6"
					{@attach fromAction(enhance)}
				>
					{#if $message?.type === 'error'}<ErrorBanner messages={$message.text} />{/if}
					<Checkbox
						name="with_residual"
						label={m.fair_with_residual()}
						hint={m.fair_with_residual_hint()}
						bind:checked={$form.with_residual}
					/>
					<div class="grid grid-cols-1 gap-6 {$form.with_residual ? 'lg:grid-cols-2' : ''}">
						{#each stagesShown as stage (stage)}
							<fieldset class="flex flex-col gap-4 rounded-md border border-border p-4">
								<legend class="px-1 text-sm font-semibold text-text">{STAGE_LABEL[stage]()}</legend>
								<SegmentedControl
									name="{stage}-mode"
									label={m.fair_mode()}
									options={modes}
									bind:value={$form[stage].mode}
								/>
								{#if $form[stage].mode === 'lef'}
									{@render rangeField(stage, 'lef', m.fair_lef(), m.fair_lef_hint())}
								{:else}
									{@render rangeField(stage, 'tef', m.fair_tef(), m.fair_tef_hint())}
									{@render rangeField(
										stage,
										'vulnerability',
										m.fair_vulnerability(),
										m.fair_vulnerability_hint()
									)}
								{/if}
								{@render rangeField(
									stage,
									'primary_loss',
									m.fair_primary_loss(),
									m.fair_primary_loss_hint({ currency: unit })
								)}
								<Checkbox
									name="{stage}-secondary"
									label={m.fair_secondary()}
									hint={m.fair_secondary_hint()}
									bind:checked={$form[stage].secondary}
								/>
								{#if $form[stage].secondary}
									{@render rangeField(stage, 'secondary_probability', m.fair_secondary_probability())}
									{@render rangeField(stage, 'secondary_loss', m.fair_secondary_loss())}
								{/if}
							</fieldset>
						{/each}
					</div>
					<div class="flex justify-end gap-2">
						<button type="button" class="btn-secondary" onclick={close}>{m.cancel()}</button>
						<button type="submit" class="btn-primary" disabled={$submitting}>
							{$submitting ? m.fair_running() : m.fair_run()}
						</button>
					</div>
				</form>
			{/snippet}
		</InlineDrawer>
	{/if}

	{#if !analysis}
		<p
			class="mt-4 flex min-h-24 items-center justify-center rounded-md border border-dashed border-border px-4 text-center text-sm text-text-muted"
		>
			{m.fair_empty()}
		</p>
	{:else if current}
		<dl class="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-live="polite">
			<div>
				<dt class="text-sm font-medium text-text-muted">{m.fair_ale()}</dt>
				<dd class="font-heading text-2xl font-semibold text-text tabular-nums">{money(current.mean)}</dd>
				{#if residual}
					<dd class="text-sm text-text-muted">{m.fair_after({ value: money(residual.mean) })}</dd>
				{/if}
			</div>
			<div>
				<dt class="text-sm font-medium text-text-muted" title={m.fair_p90_hint()}>{m.fair_p90()}</dt>
				<dd class="font-heading text-2xl font-semibold text-text tabular-nums">{money(current.p90)}</dd>
				{#if residual}
					<dd class="text-sm text-text-muted">{m.fair_after({ value: money(residual.p90) })}</dd>
				{/if}
			</div>
			<div>
				<dt class="text-sm font-medium text-text-muted">{m.fair_p95()}</dt>
				<dd class="font-heading text-2xl font-semibold text-text tabular-nums">{money(current.p95)}</dd>
				{#if residual}
					<dd class="text-sm text-text-muted">{m.fair_after({ value: money(residual.p95) })}</dd>
				{/if}
			</div>
			<div>
				<dt class="text-sm font-medium text-text-muted">{m.fair_chance()}</dt>
				<dd class="font-heading text-2xl font-semibold text-text tabular-nums">
					{formatPercent(current.loss_year_probability * 100)}
				</dd>
				{#if residual}
					<dd class="text-sm text-text-muted">
						{m.fair_after({ value: formatPercent(residual.loss_year_probability * 100) })}
					</dd>
				{/if}
			</div>
		</dl>
		<div class="mt-6">
			<ChartPanel
				id="fair-curve"
				title={m.fair_curve_title()}
				description={m.fair_curve_body()}
				empty={false}
				emptyText={m.fair_empty()}
			>
				{#snippet chart()}
					<EChart
						label={residual
							? m.fair_curve_alt({ current: money(current.mean), residual: money(residual.mean) })
							: m.fair_curve_alt_current({ current: money(current.mean) })}
						option={(t) =>
							exceedanceOption(
								analysis!,
								{
									current: m.rs_current(),
									residual: m.rs_residual(),
									loss: m.fair_loss(),
									chance: m.fair_chance_axis()
								},
								t
							)}
					/>
				{/snippet}
				{#snippet table()}
					<table class="w-full text-sm">
						<thead class="text-left text-text-muted">
							<tr>
								<th scope="col" class="py-2 pr-4 font-medium">{m.fair_loss()}</th>
								<th scope="col" class="py-2 pr-4 text-right font-medium">{m.rs_current()}</th>
								{#if residual}
									<th scope="col" class="py-2 text-right font-medium">{m.rs_residual()}</th>
								{/if}
							</tr>
						</thead>
						<tbody>
							{#each exceedanceRows(analysis!) as row (row.loss)}
								<tr class="border-t border-border">
									<td class="py-2 pr-4 tabular-nums">{money(row.loss)}</td>
									<td class="py-2 pr-4 text-right tabular-nums">{formatPercent(row.current * 100)}</td>
									{#if residual}
										<td class="py-2 text-right tabular-nums">
											{formatPercent((row.residual ?? 0) * 100)}
										</td>
									{/if}
								</tr>
							{/each}
						</tbody>
					</table>
				{/snippet}
				{#snippet footer()}
					{m.fair_iterations({ count: analysis!.iterations.toLocaleString(), currency: unit })}
				{/snippet}
			</ChartPanel>
		</div>
	{/if}
</section>

<ConfirmModal
	bind:open={removeOpen}
	title={m.fair_remove()}
	body={m.fair_remove_confirm()}
	confirmLabel={m.fair_remove()}
	busy={removing}
	error={removeError}
	onconfirm={remove}
/>
