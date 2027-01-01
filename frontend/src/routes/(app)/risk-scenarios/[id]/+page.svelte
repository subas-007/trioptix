<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { goto } from '$app/navigation';
	import { superForm } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { asLabel } from '#lib/utils/case.ts';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import FairAnalysis from '#lib/components/FairAnalysis.svelte';
	import RiskLevelChip from '#lib/components/RiskLevelChip.svelte';
	import AutocompleteSelect from '#lib/components/fields/AutocompleteSelect.svelte';
	import DateField from '#lib/components/fields/DateField.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import DeleteConfirmModal from '#lib/components/Modals/DeleteConfirmModal.svelte';
	import GapControlForm from '#lib/components/GapControlForm.svelte';
	import InlineDrawer from '#lib/components/InlineDrawer.svelte';
	import { drawers, toggleDrawer } from '#lib/utils/drawers.svelte.ts';
	import { isDrawable } from '#lib/components/RiskMatrixGrid.svelte';
	import { getModel, labelOf, type UrlModel } from '#lib/utils/crud.ts';
	import type { GapMessage } from '#lib/utils/gap.ts';
	import { formatDay } from '#lib/utils/format.ts';
	import { NOT_RATED, levelOf, residualAboveCurrent, STAGES, type Stage } from '#lib/utils/risk.ts';
	import { scenarioSchema } from './schema.ts';

	/**
	 * Scenario editor (Spec §11.3 item 7): inherent, current and residual ratings side by side, each
	 * with its level as it will be saved; Ctrl/Cmd+S saves; leaving with changes asks first.
	 */
	let { data } = $props();
	let formElement = $state<HTMLFormElement | null>(null);
	const GAP = 'gap-drawer';
	let deleteOpen = $state(false);

	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data.form, {
		validators: zod4Client(scenarioSchema),
		resetForm: false,
		dataType: 'form',
		invalidateAll: true,
		taintedMessage: m.ca_unsaved(),
		onUpdated({ form: f }) {
			if (f.message?.type === 'success') toast.success(f.message.text);
		}
	});

	const rights = $derived((data.scenario.permissions ?? {}) as Record<string, boolean>);
	const acceptance = $derived(
		data.scenario.acceptance as {
			id: string;
			name: string;
			expiry_date: string | null;
			expired: boolean;
		} | null
	);
	const canChange = $derived(Boolean(rights.change));
	const definition = $derived(isDrawable(data.definition) ? data.definition : null);
	const notRated = { value: String(NOT_RATED), label: m.risk_not_rated() };
	const probabilities = $derived([
		notRated,
		...(definition?.probability ?? []).map((s) => ({ value: String(s.id), label: s.name }))
	]);
	const impacts = $derived([
		notRated,
		...(definition?.impact ?? []).map((s) => ({ value: String(s.id), label: s.name }))
	]);
	const preview = (stage: Stage) =>
		definition
			? levelOf(definition, Number($form[`${stage}_proba`]), Number($form[`${stage}_impact`]))
			: null;
	const residualHigh = $derived(
		residualAboveCurrent(preview('current')?.id ?? NOT_RATED, preview('residual')?.id ?? NOT_RATED)
	);
	const STAGE_LABEL: Record<Stage, () => string> = {
		inherent: () => m.rs_inherent(),
		current: () => m.rs_current(),
		residual: () => m.rs_residual()
	};
	const STAGE_HINT: Record<Stage, () => string> = {
		inherent: () => m.rs_inherent_hint(),
		current: () => m.rs_current_hint(),
		residual: () => m.rs_residual_hint()
	};

	let created = $state<Record<string, string>>({});
	const refs = $derived({ ...data.refs, ...created });

	function onGapSaved(msg: GapMessage) {
		toast.success(msg.text);
		if (msg.id && !$form.applied_controls.includes(msg.id)) {
			created = { ...created, [msg.id]: msg.str ?? msg.id };
			$form.applied_controls = [...$form.applied_controls, msg.id];
		}
	}

	function picker(target: UrlModel) {
		const def = getModel(target)!;
		return {
			endpoint: `/fe-api/${def.endpoint}/`,
			toOption: (o: Record<string, unknown>) => ({ value: String(o.id), label: labelOf(def, o) })
		};
	}

	function onKeydown(event: KeyboardEvent) {
		if (event.key.toLowerCase() !== 's' || !(event.metaKey || event.ctrlKey)) return;
		event.preventDefault();
		if (canChange) formElement?.requestSubmit();
	}
</script>

<svelte:window onkeydown={onKeydown} />

<div class="flex max-w-5xl flex-col gap-6">
	<section aria-labelledby="scenario-heading" class="card">
		<div class="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
			<h2 id="scenario-heading" class="flex-1 text-base font-semibold text-text">{m.rs_summary()}</h2>
			<RiskLevelChip level={preview('current')} />
			{#if rights.delete}
				<button type="button" class="btn-danger" onclick={() => (deleteOpen = true)}>
					{m.action_delete()}
				</button>
			{/if}
		</div>
		<dl class="grid grid-cols-1 gap-x-6 gap-y-4 p-4 sm:grid-cols-[12rem_1fr]">
			<dt class="text-sm font-medium text-text-muted">{m.f_risk_assessment()}</dt>
			<dd class="text-sm text-text">
				<a class="link" href="/risk-assessments/{data.assessment.id}">{data.assessment.name}</a>
			</dd>
			<dt class="text-sm font-medium text-text-muted">{m.f_ref_id()}</dt>
			<dd class="text-sm text-text">{data.scenario.ref_id || m.none()}</dd>
			<dt class="text-sm font-medium text-text-muted">{asLabel(m.model_riskacceptance())}</dt>
			<dd class="text-sm text-text">
				{#if acceptance}
					<a class="link" href="/risk-acceptances/{acceptance.id}">{acceptance.name}</a>
					{#if acceptance.expiry_date}
						<span class="text-text-muted">
							· {m.rs_accepted_until({ date: formatDay(acceptance.expiry_date) })}
						</span>
					{/if}
					{#if acceptance.expired}
						<span class="font-medium text-danger-text">({m.expired_marker()})</span>
					{/if}
				{:else}
					{m.rs_not_accepted()}
				{/if}
			</dd>
		</dl>
	</section>

	<form
		method="POST"
		action="?/save"
		novalidate
		class="flex flex-col gap-6"
		bind:this={formElement}
		{@attach fromAction(enhance)}
	>
		{#if data.assessment.is_locked}
			<p role="status" class="card px-4 py-3 text-sm text-text-muted">{m.ra_locked_notice()}</p>
		{:else if !canChange}
			<p role="status" class="card px-4 py-3 text-sm text-text-muted">{m.rs_read_only_notice()}</p>
		{/if}
		{#if $message?.type === 'error'}<ErrorBanner messages={$message.text} />{/if}

		<section aria-labelledby="context-heading" class="card p-6">
			<h2 id="context-heading" class="mb-4 text-base font-semibold text-text">{m.rs_context_title()}</h2>
			<fieldset disabled={!canChange} class="flex flex-col gap-4">
				<legend class="sr-only">{m.rs_context_title()}</legend>
				<TextField
					name="name"
					label={m.f_name()}
					required
					maxlength={200}
					bind:value={$form.name}
					errors={$errors.name}
				/>
				<TextArea
					name="description"
					label={m.f_description()}
					bind:value={$form.description}
					errors={$errors.description}
				/>
				<AutocompleteSelect
					name="assets"
					label={m.model_asset_plural()}
					multiple
					bind:value={$form.assets}
					{...picker('assets')}
					{refs}
					errors={$errors.assets as string[] | undefined}
				/>
				<AutocompleteSelect
					name="threats"
					label={m.model_threat_plural()}
					multiple
					bind:value={$form.threats}
					{...picker('threats')}
					{refs}
					errors={$errors.threats as string[] | undefined}
				/>
				<AutocompleteSelect
					name="vulnerabilities"
					label={m.model_vulnerability_plural()}
					multiple
					bind:value={$form.vulnerabilities}
					{...picker('vulnerabilities')}
					{refs}
					errors={$errors.vulnerabilities as string[] | undefined}
				/>
			</fieldset>
		</section>

		<section aria-labelledby="rating-heading" class="card p-6">
			<h2 id="rating-heading" class="text-base font-semibold text-text">{m.rs_rating_title()}</h2>
			<p class="mt-1 mb-4 text-sm text-text-muted">{m.ra_heatmap_note()}</p>
			{#if !definition}
				<p class="text-sm text-text-muted">{m.matrix_invalid()}</p>
			{:else}
				<div class="grid grid-cols-1 gap-6 md:grid-cols-3">
					{#each STAGES as stage (stage)}
						<fieldset disabled={!canChange} class="flex flex-col gap-4 rounded-md border border-border p-4">
							<legend class="px-1 text-sm font-semibold text-text">{STAGE_LABEL[stage]()}</legend>
							<p class="text-sm text-text-muted">{STAGE_HINT[stage]()}</p>
							<Select
								name="{stage}_proba"
								label={m.matrix_probability()}
								options={probabilities}
								required
								bind:value={$form[`${stage}_proba`]}
								errors={$errors[`${stage}_proba`]}
							/>
							<Select
								name="{stage}_impact"
								label={m.matrix_impact()}
								options={impacts}
								required
								bind:value={$form[`${stage}_impact`]}
								errors={$errors[`${stage}_impact`]}
							/>
							<div aria-live="polite">
								<span class="label">{m.rs_level()}</span>
								<RiskLevelChip level={preview(stage)} />
							</div>
						</fieldset>
					{/each}
				</div>
				{#if residualHigh}
					<p
						role="status"
						class="mt-4 rounded-md border border-warning-fg/30 bg-warning-bg px-4 py-3 text-sm text-warning-fg"
					>
						{m.rs_residual_warning()}
					</p>
				{/if}
			{/if}
		</section>

		<section aria-labelledby="controls-heading" class="card p-6">
			<h2 id="controls-heading" class="mb-4 text-base font-semibold text-text">{m.ca_controls_title()}</h2>
			<fieldset disabled={!canChange} class="flex flex-col gap-4">
				<legend class="sr-only">{m.ca_controls_title()}</legend>
				<AutocompleteSelect
					name="existing_applied_controls"
					label={m.rs_existing_controls()}
					multiple
					bind:value={$form.existing_applied_controls}
					{...picker('applied-controls')}
					{refs}
					hint={m.rs_existing_controls_hint()}
					errors={$errors.existing_applied_controls as string[] | undefined}
				/>
				<AutocompleteSelect
					name="applied_controls"
					label={m.rs_additional_controls()}
					multiple
					bind:value={$form.applied_controls}
					{...picker('applied-controls')}
					{refs}
					hint={m.rs_additional_controls_hint()}
					errors={$errors.applied_controls as string[] | undefined}
				/>
				{#if canChange && rights.create_control}
					<div>
						<button
							type="button"
							class="btn-secondary"
							aria-expanded={drawers.active === GAP}
							aria-controls={GAP}
							onclick={() => toggleDrawer(GAP)}
						>
							{m.gap_open()}
						</button>
					</div>
				{/if}
			</fieldset>
		</section>

		<section aria-labelledby="treatment-heading" class="card p-6">
			<h2 id="treatment-heading" class="mb-4 text-base font-semibold text-text">{m.rs_treatment_title()}</h2>
			<fieldset disabled={!canChange} class="flex flex-col gap-4">
				<legend class="sr-only">{m.rs_treatment_title()}</legend>
				<Select
					name="treatment"
					label={m.f_treatment()}
					options={data.choices['risk-scenarios/treatment'] ?? []}
					required
					bind:value={$form.treatment}
					errors={$errors.treatment}
				/>
				<AutocompleteSelect
					name="owner"
					label={m.f_owner()}
					multiple
					bind:value={$form.owner}
					{...picker('users')}
					{refs}
					errors={$errors.owner as string[] | undefined}
				/>
				<DateField
					name="target_treatment_date"
					label={m.rs_target_date()}
					bind:value={$form.target_treatment_date}
					errors={$errors.target_treatment_date}
				/>
				<Select
					name="strength_of_knowledge"
					label={m.rs_knowledge()}
					options={data.choices['risk-scenarios/strength_of_knowledge'] ?? []}
					required
					bind:value={$form.strength_of_knowledge}
					errors={$errors.strength_of_knowledge}
				/>
				<AutocompleteSelect
					name="qualifications"
					label={m.rs_qualifications()}
					multiple
					bind:value={$form.qualifications}
					options={data.choices['risk-scenarios/qualifications'] ?? []}
					errors={$errors.qualifications as string[] | undefined}
				/>
				<TextArea
					name="justification"
					label={m.rs_justification()}
					bind:value={$form.justification}
					errors={$errors.justification}
				/>
			</fieldset>
		</section>

		{#if canChange}
			<div class="flex justify-end gap-2 pt-2">
				<a class="btn-secondary" href="/risk-assessments/{data.assessment.id}">{m.cancel()}</a>
				<button type="submit" class="btn-primary" disabled={$submitting}>
					{$submitting ? m.saving() : m.save()}
				</button>
			</div>
		{/if}
	</form>
	<!-- Outside the scenario form (forms do not nest). -->
	{#if rights.create_control}
		<InlineDrawer id={GAP} framed title={m.gap_title()} description={m.gap_body()}>
			{#snippet children({ close })}
				<GapControlForm
					data={data.gapForm}
					action="?/gap"
					priorities={data.priorities}
					oncancel={close}
					onsaved={(msg) => {
						close();
						onGapSaved(msg);
					}}
				/>
			{/snippet}
		</InlineDrawer>
	{/if}
	<FairAnalysis
		scenarioId={String(data.scenario.id)}
		analysis={data.fair}
		currency={data.currency}
		data={data.fairForm}
		canChange={canChange && !data.assessment.is_locked}
	/>
</div>

<DeleteConfirmModal
	bind:open={deleteOpen}
	endpoint="risk-scenarios"
	id={String(data.scenario.id)}
	name={String(data.scenario.name)}
	ondeleted={() => goto(`/risk-assessments/${data.assessment.id}`)}
/>
