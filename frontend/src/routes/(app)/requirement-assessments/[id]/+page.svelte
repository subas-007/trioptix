<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { superForm } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { asLabel } from '#lib/utils/case.ts';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import ResultBadge from '#lib/components/ResultBadge.svelte';
	import Checkbox from '#lib/components/fields/Checkbox.svelte';
	import NumberField from '#lib/components/fields/NumberField.svelte';
	import SegmentedControl from '#lib/components/fields/SegmentedControl.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import AutocompleteSelect from '#lib/components/fields/AutocompleteSelect.svelte';
	import GapControlForm from '#lib/components/GapControlForm.svelte';
	import InlineDrawer from '#lib/components/InlineDrawer.svelte';
	import { closeDrawer, drawers, toggleDrawer } from '#lib/utils/drawers.svelte.ts';
	import EvidenceUploadForm from '#lib/components/EvidenceUploadForm.svelte';
	import { getModel, labelOf } from '#lib/utils/crud.ts';
	import type { GapMessage } from '#lib/utils/gap.ts';
	import QuestionAddForm from '#lib/components/QuestionAddForm.svelte';
	import QuestionAnswers, { type Answers } from '#lib/components/QuestionAnswers.svelte';
	import { enhance as kitEnhance } from '$app/forms';
	import { requirementSchema } from './schema.ts';

	/** Requirement page (Spec §11.3 item 3, FR-UI-04): Ctrl/Cmd+S saves; leaving with changes asks first. */
	let { data, form: actionResult } = $props();
	let formElement = $state<HTMLFormElement | null>(null);

	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data.form, {
		validators: zod4Client(requirementSchema),
		resetForm: false,
		dataType: 'form',
		invalidateAll: true,
		taintedMessage: m.ca_unsaved(),
		onUpdated({ form: f }) {
			if (f.message?.type === 'success') toast.success(f.message.text);
		}
	});

	const assessable = $derived(Boolean(data.node.assessable));
	const canChange = $derived(Boolean(data.ra.permissions?.change));
	const scoreOptions = $derived(
		data.audit.scores_definition.map((s) => ({ value: String(s.score), label: `${s.score} – ${s.name}` }))
	);
	const reviewOptions = $derived(
		data.reviewStates.map((o) => (o.value === '' ? { ...o, label: m.ca_review_none() } : o))
	);
	const resultLabel = $derived(data.results.find((r) => r.value === data.ra.result)?.label ?? '');
	const controlsDef = getModel('applied-controls')!;
	const evidencesDef = getModel('evidences')!;
	const GAP = 'gap-drawer';
	const UPLOAD = 'upload-drawer';
	let uploaded = $state<Record<string, string>>({});
	const evidenceRefs = $derived({
		...Object.fromEntries(data.evidences.map((e) => [e.id, e.str])),
		...uploaded
	});
	const uploadErrors = $derived(
		actionResult && 'uploadErrors' in actionResult ? actionResult.uploadErrors : null
	);

	function onUploaded(saved: { id: string; str: string }) {
		closeDrawer(UPLOAD);
		// Already linked by the API; keep it in the form so a later save does not unlink it.
		if (saved.id && !$form.evidences.includes(saved.id)) {
			uploaded = { ...uploaded, [saved.id]: saved.str || saved.id };
			$form.evidences = [...$form.evidences, saved.id];
		}
	}
	let created = $state<Record<string, string>>({});
	const controlRefs = $derived({
		...Object.fromEntries(data.controls.map((c) => [c.id, c.str])),
		...created
	});
	const rights = $derived((data.ra.permissions ?? {}) as Record<string, boolean>);
	// §7.10: offered for a gap, i.e. a (partially) non-compliant result as currently chosen.
	const isGap = $derived($form.result === 'non_compliant' || $form.result === 'partially_compliant');

	function onGapSaved(msg: GapMessage) {
		toast.success(msg.text);
		if (msg.id && !$form.applied_controls.includes(msg.id)) {
			created = { ...created, [msg.id]: msg.str ?? msg.id };
			$form.applied_controls = [...$form.applied_controls, msg.id];
		}
	}
	const text = (value: unknown) => (typeof value === 'string' && value.trim() ? value : m.none());
	// FR-ASG-09: the open assignment holding this requirement, for the banner.
	const assignment = $derived(
		data.ra.assignment as { id: string; status: string; assignees: string[] } | null | undefined
	);
	const assignmentStatus = $derived(
		data.assignmentStatuses.find((s) => s.value === assignment?.status)?.label ?? assignment?.status ?? ''
	);

	// R2-4: questions (the library's, then the audit's own) and what their answers set.
	const QUESTION = 'question-drawer';
	const localIds = $derived(data.localQuestions.map((q) => q.id));
	const parseAnswers = (raw: string): Answers => {
		try {
			return JSON.parse(raw) as Answers;
		} catch {
			return {};
		}
	};
	let removeForm = $state<HTMLFormElement | null>(null);
	let removeList = $state('[]');
	function removeQuestion(id: string) {
		removeList = JSON.stringify(data.localQuestions.filter((q) => q.id !== id));
		// After the value reaches the hidden input.
		queueMicrotask(() => removeForm?.requestSubmit());
	}
	const questionError = $derived(
		actionResult && 'actionError' in actionResult ? String(actionResult.actionError) : null
	);

	function onKeydown(event: KeyboardEvent) {
		if (event.key.toLowerCase() !== 's' || !(event.metaKey || event.ctrlKey)) return;
		// Never the browser's own "Save page"; save the form only when it may change.
		event.preventDefault();
		if (canChange && assessable) formElement?.requestSubmit();
	}
</script>

<svelte:window onkeydown={onKeydown} />

<div class="flex max-w-4xl flex-col gap-6">
	{#if assignment}
		<p role="status" class="card px-4 py-3 text-sm text-text">
			{#if rights.assignee_only}
				{m.asg_banner_assignee({ status: assignmentStatus })}
			{:else}
				{m.asg_banner_team({ status: assignmentStatus, names: assignment.assignees.join(', ') })}
				<a class="link underline" href="/compliance-assessments/{data.audit.id}/assignments">
					{m.asg_view_assignments()}
				</a>
			{/if}
		</p>
	{/if}
	<section aria-labelledby="requirement-heading" class="card">
		<div class="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
			<h2 id="requirement-heading" class="flex-1 text-base font-semibold text-text">
				{m.ca_requirement()}
			</h2>
			{#if assessable}
				<ResultBadge result={String(data.ra.result)} label={resultLabel} />
			{/if}
		</div>
		<dl class="grid grid-cols-1 gap-x-6 gap-y-4 p-4 sm:grid-cols-[12rem_1fr]">
			<dt class="text-sm font-medium text-text-muted">{asLabel(m.model_complianceassessment())}</dt>
			<dd class="text-sm text-text">
				<a class="link" href="/compliance-assessments/{data.audit.id}">{data.audit.name}</a>
			</dd>
			<dt class="text-sm font-medium text-text-muted">{m.f_description()}</dt>
			<dd class="text-sm break-words whitespace-pre-line text-text">{text(data.node.description)}</dd>
			<dt class="text-sm font-medium text-text-muted">{m.f_annotation()}</dt>
			<dd class="text-sm break-words whitespace-pre-line text-text">{text(data.node.annotation)}</dd>
			<dt class="text-sm font-medium text-text-muted">{m.f_typical_evidence()}</dt>
			<dd class="text-sm break-words whitespace-pre-line text-text">{text(data.node.typical_evidence)}</dd>
		</dl>
	</section>

	{#if !assessable}
		<section aria-labelledby="assessment-heading" class="card p-6">
			<h2 id="assessment-heading" class="text-base font-semibold text-text">{m.ca_assessment_title()}</h2>
			<p class="mt-1 text-sm text-text-muted">{m.ca_section_notice()}</p>
		</section>
	{:else}
		<section aria-labelledby="assessment-heading" class="card p-6">
			<h2 id="assessment-heading" class="text-base font-semibold text-text">{m.ca_assessment_title()}</h2>
			<p class="mt-1 mb-4 text-sm text-text-muted">
				{#if data.ra.archived}
					{m.ra_archived_notice()}
				{:else if data.audit.is_locked}
					{m.ca_locked_notice()}
				{:else if !canChange}
					{m.ca_read_only_notice()}
				{:else}
					{m.ca_save_hint()}
				{/if}
			</p>
			<form
				method="POST"
				action="?/save"
				novalidate
				class="flex flex-col gap-4"
				bind:this={formElement}
				{@attach fromAction(enhance)}
			>
				{#if $message?.type === 'error'}<ErrorBanner messages={$message.text} />{/if}
				{#if rights.assignee_only}<input type="hidden" name="assignee_only" value="true" />{/if}
				{#if data.questions.length}
					<input type="hidden" name="has_questions" value="true" />
					<fieldset disabled={!canChange} class="flex flex-col gap-4 border-b border-border pb-4">
						<legend class="float-left text-sm font-semibold text-text">{m.q_title()}</legend>
						<p class="hint clear-both">
							{data.computed.result || data.computed.score ? m.q_computed_hint() : m.q_plain_hint()}
						</p>
						<QuestionAnswers
							questions={data.questions}
							bind:answers={
								() => parseAnswers($form.answers_json), (v) => ($form.answers_json = JSON.stringify(v))
							}
							disabled={!canChange}
							local={rights.review ? localIds : []}
							onremove={removeQuestion}
							errors={$errors.answers_json}
						/>
					</fieldset>
				{/if}
				{#if data.computed.result}
					<input type="hidden" name="computed_result" value="true" />
					<input type="hidden" name="result" value={$form.result} />
				{/if}
				{#if data.computed.score}<input type="hidden" name="computed_score" value="true" />{/if}
				<fieldset disabled={!canChange} class="flex flex-col gap-4">
					<SegmentedControl
						name={data.computed.result ? 'result_shown' : 'result'}
						label={m.ca_result()}
						options={data.results}
						required
						disabled={data.computed.result}
						hint={data.computed.result
							? m.q_result_from_answers()
							: data.ra.inferred_from_str
								? m.ra_inferred_hint({ source: String(data.ra.inferred_from_str) })
								: undefined}
						bind:value={$form.result}
						errors={$errors.result}
					/>
					<Select
						name="status"
						label={m.f_status()}
						options={data.statuses}
						required
						bind:value={$form.status}
						errors={$errors.status}
					/>
					{#if data.computed.score}
						<div>
							<p class="label">{m.metric_score()}</p>
							<p class="text-sm text-text">{data.ra.score ?? m.q_score_pending()}</p>
							<p class="hint">{m.q_score_from_answers()}</p>
						</div>
					{:else}
						<Checkbox name="is_scored" label={m.ca_is_scored()} bind:checked={$form.is_scored} />
					{/if}
					{#if $form.is_scored && !data.computed.score}
						{#if scoreOptions.length}
							<Select
								name="score"
								label={m.metric_score()}
								options={scoreOptions}
								required
								bind:value={
									() => ($form.score === null ? '' : String($form.score)),
									(v) => ($form.score = v === '' ? null : Number(v))
								}
								errors={$errors.score}
							/>
						{:else}
							<NumberField
								name="score"
								label={m.metric_score()}
								min={data.audit.min_score}
								max={data.audit.max_score}
								required
								hint={m.ca_score_hint({ min: data.audit.min_score, max: data.audit.max_score })}
								bind:value={
									() => $form.score ?? undefined,
									(v) => ($form.score = typeof v === 'number' && !Number.isNaN(v) ? v : null)
								}
								errors={$errors.score}
							/>
						{/if}
					{/if}
					<TextArea
						name="observation"
						label={m.f_observation()}
						hint={m.ca_observation_hint()}
						bind:value={$form.observation}
						errors={$errors.observation}
					/>
				</fieldset>

				<fieldset disabled={!canChange} class="flex flex-col gap-3 border-t border-border pt-4">
					<legend class="float-left text-sm font-semibold text-text">{m.ca_controls_title()}</legend>
					<AutocompleteSelect
						name="applied_controls"
						label={m.model_appliedcontrol_plural()}
						multiple
						bind:value={$form.applied_controls}
						endpoint="/fe-api/applied-controls/"
						toOption={(o) => ({ value: String(o.id), label: labelOf(controlsDef, o) })}
						refs={controlRefs}
						hint={m.ca_controls_hint()}
						errors={$errors.applied_controls as string[] | undefined}
					/>
					{#if data.controls.length}
						<ul class="flex flex-col gap-1 text-sm">
							{#each data.controls as control (control.id)}
								<li><a class="link" href="/applied-controls/{control.id}">{control.str}</a></li>
							{/each}
						</ul>
					{/if}
					{#if canChange && rights.create_control && isGap}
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

				<fieldset disabled={!canChange} class="flex flex-col gap-3 border-t border-border pt-4">
					<legend class="float-left text-sm font-semibold text-text">{m.ca_evidences_title()}</legend>
					<AutocompleteSelect
						name="evidences"
						label={m.model_evidence_plural()}
						multiple
						bind:value={$form.evidences}
						endpoint="/fe-api/evidences/"
						toOption={(o) => ({ value: String(o.id), label: labelOf(evidencesDef, o) })}
						refs={evidenceRefs}
						hint={m.ca_evidences_hint()}
						errors={$errors.evidences as string[] | undefined}
					/>
					{#if data.evidences.length}
						<ul class="flex flex-col gap-1 text-sm">
							{#each data.evidences as item (item.id)}
								<li><a class="link" href="/evidences/{item.id}">{item.str}</a></li>
							{/each}
						</ul>
					{/if}
					{#if canChange && rights.upload_evidence}
						<div>
							<button
								type="button"
								class="btn-secondary"
								aria-expanded={drawers.active === UPLOAD}
								aria-controls={UPLOAD}
								onclick={() => toggleDrawer(UPLOAD)}
							>
								{m.ca_upload_evidence()}
							</button>
						</div>
					{/if}
				</fieldset>

				{#if !rights.assignee_only}
					<fieldset disabled={!canChange} class="flex flex-col gap-4 border-t border-border pt-4">
						<legend class="float-left text-sm font-semibold text-text">{m.ca_review_title()}</legend>
						<Select
							name="review_state"
							label={m.ca_review_state()}
							options={reviewOptions}
							bind:value={$form.review_state}
							errors={$errors.review_state}
						/>
						<TextArea
							name="review_observation"
							label={m.ca_review_note()}
							bind:value={$form.review_observation}
							errors={$errors.review_observation}
						/>
					</fieldset>
				{/if}

				{#if canChange && rights.review}
					<div class="border-t border-border pt-4">
						<button
							type="button"
							class="btn-secondary"
							aria-expanded={drawers.active === QUESTION}
							aria-controls={QUESTION}
							onclick={() => toggleDrawer(QUESTION)}
						>
							{m.q_add()}
						</button>
					</div>
				{/if}

				{#if canChange}
					<div class="flex justify-end gap-2 pt-2">
						<a class="btn-secondary" href="/compliance-assessments/{data.audit.id}">{m.cancel()}</a>
						<button type="submit" class="btn-primary" disabled={$submitting}>
							{$submitting ? m.saving() : m.save()}
						</button>
					</div>
				{/if}
			</form>
			<!-- Outside the answer form (forms do not nest); each pushes the page down below it. -->
			{#if canChange && rights.review}
				{#if questionError}<div class="mt-4"><ErrorBanner messages={questionError} /></div>{/if}
				<form
					method="POST"
					action="?/questions"
					class="hidden"
					bind:this={removeForm}
					{@attach fromAction(kitEnhance, () => () => async ({ result, update }) => {
						if (result.type === 'success') toast.success(m.q_removed());
						await update({ reset: false });
					})}
				>
					<input type="hidden" name="local_questions" value={removeList} />
				</form>
				<InlineDrawer id={QUESTION} framed class="mt-6" title={m.q_add()} description={m.q_add_body()}>
					{#snippet children({ close })}
						<QuestionAddForm
							action="?/questions"
							existing={data.localQuestions}
							taken={data.questions.map((q) => q.id)}
							results={data.results}
							oncancel={close}
							ondone={close}
						/>
					{/snippet}
				</InlineDrawer>
			{/if}
			{#if rights.create_control}
				<InlineDrawer id={GAP} framed class="mt-6" title={m.gap_title()} description={m.gap_body()}>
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
			{#if rights.upload_evidence}
				<InlineDrawer
					id={UPLOAD}
					framed
					class="mt-6"
					title={m.ca_upload_evidence()}
					description={m.ca_upload_evidence_body()}
				>
					{#snippet children({ close })}
						<EvidenceUploadForm
							action="?/upload"
							withName
							errors={uploadErrors}
							submitLabel={m.evidence_upload_submit()}
							onuploaded={onUploaded}
							oncancel={close}
							invalidate={false}
							sticky
						/>
					{/snippet}
				</InlineDrawer>
			{/if}
		</section>
	{/if}
</div>
