<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { DropdownMenu } from 'bits-ui';
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import AuditMetrics, { type AuditFigures } from '#lib/components/AuditMetrics.svelte';
	import DetailView from '#lib/components/DetailView.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import ConfirmModal from '#lib/components/Modals/ConfirmModal.svelte';
	import ModalFrame from '#lib/components/Modals/ModalFrame.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import { formatDate } from '#lib/utils/format.ts';
	import type { Ref } from '#lib/types.ts';
	import ResultBadge from '#lib/components/ResultBadge.svelte';
	import AuditShares from '#lib/components/AuditShares.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import Checkbox from '#lib/components/fields/Checkbox.svelte';
	import type { AuditSection } from '#lib/utils/tree.ts';
	import Select from '#lib/components/fields/Select.svelte';
	import type { InferOutcome } from './+page.server';

	/** Audit detail (Spec §11.3 item 2): summary and actions, figures, groups, requirements by section. */
	let { data, form } = $props();

	let search = $state('');
	let resultFilter = $state('');
	let showUnselected = $state(false);
	let confirmOpen = $state(false);
	let forcing = $state(false);
	let forceForm = $state<HTMLFormElement | null>(null);
	let forceError = $state<string | null>(null);
	let savingGroups = $state(false);
	/** The groups are a setting: one line until the user chooses to change them (UI review). */
	let groupsOpen = $state(false);
	// svelte-ignore state_referenced_locally
	let chosenGroups = $state<string[]>(
		(data.obj.selected_implementation_groups as string[] | null) ?? data.groups.map((g) => g.ref_id)
	);

	const locked = $derived(Boolean(data.obj.is_locked));
	const rights = $derived((data.obj.permissions ?? {}) as Record<string, boolean>);
	const canChange = $derived(Boolean(rights.change));
	const resultLabel = (value: string) => data.results.find((r) => r.value === value)?.label ?? value;
	const statusLabel = (value: string) => data.statuses.find((s) => s.value === value)?.label ?? value;
	const actionError = $derived(form && 'actionError' in form ? String(form.actionError) : null);
	const resultError = $derived(form && 'resultError' in form ? String(form.resultError) : null);
	const INDENT = ['', 'pl-8', 'pl-12', 'pl-16'];
	const savedGroups = $derived(
		((data.obj.selected_implementation_groups as string[] | null) ?? data.groups.map((g) => g.ref_id))
			.map((id) => data.groups.find((g) => g.ref_id === id)?.name ?? id)
			.join(', ')
	);

	$effect(() => {
		if (form && 'doneBlocked' in form) {
			forceError = null;
			confirmOpen = true;
		}
	});

	// R2-4: the reviewer's verdict, in a dialog (a request for changes says what).
	// R2-5: take not-assessed results from another audit, preview first.
	let inferOpen = $state(false);
	let inferSource = $state('');
	let inferBusy = $state(false);
	let inferError = $state<string | null>(null);
	let inferPreview = $state<InferOutcome | null>(null);
	const inferOptions = $derived(
		data.inferSources.map((s) => ({
			value: s.id,
			label: s.mapping_sets.length
				? m.infer_source_option({ audit: s.str, framework: s.framework_str })
				: m.infer_source_same({ audit: s.str, perimeter: s.perimeter_str })
		}))
	);
	function openInfer() {
		inferSource = '';
		inferPreview = null;
		inferError = null;
		inferOpen = true;
	}
	let verdictOpen = $state(false);
	let verdict = $state<'validate' | 'request-changes'>('validate');
	let verdictBusy = $state(false);
	let verdictError = $state<string | null>(null);
	const askVerdict = (v: 'validate' | 'request-changes') => {
		verdict = v;
		verdictError = null;
		verdictOpen = true;
	};
	const reviewStateLabel = (value: unknown) =>
		data.reviewStates.find((s) => s.value === value)?.label ?? String(value);
	const EXPORTS = [
		['csv', () => m.export_fmt_csv()],
		['xlsx', () => m.export_xlsx()],
		['pdf', () => m.export_pdf()]
	] as const;

	type Row = AuditSection['rows'][number];
	function visible(row: Row): boolean {
		const ra = row.node.assessment;
		if (!row.node.assessable) return !search && !resultFilter;
		if (!ra) return false;
		if (!showUnselected && !ra.selected) return false;
		if (resultFilter && ra.result !== resultFilter) return false;
		const text = `${row.node.ref_id} ${row.node.name}`.toLowerCase();
		return !search || text.includes(search.trim().toLowerCase());
	}
	const shown = $derived(
		(data.sections ?? [])
			.map((s) => ({ ...s, rows: s.rows.filter(visible) }))
			.filter((s) => s.rows.some((r) => r.node.assessable))
	);
	const shownIds = $derived(new Set(shown.map((s) => s.node.id)));
	function counts(section: AuditSection) {
		const inA = section.rows.filter((r) => r.node.assessable && r.node.assessment?.selected);
		return {
			done: inA.filter((r) => r.node.assessment?.result !== 'not_assessed').length,
			total: inA.length
		};
	}

	const saved = (text: string) => () => {
		return async ({ result, update }: { result: { type: string }; update: () => Promise<void> }) => {
			if (result.type === 'success') toast.success(text);
			await update();
		};
	};
</script>

{#key data.obj.id}
	<DetailView urlModel="compliance-assessments" obj={data.obj} choices={data.choices} schema={data.schema}>
		{#snippet actions()}
			{#if data.myReview}
				<button type="button" class="btn-primary" onclick={() => askVerdict('validate')}>
					{m.rv_validate()}
				</button>
				<button type="button" class="btn-secondary" onclick={() => askVerdict('request-changes')}>
					{m.rv_request_changes()}
				</button>
			{/if}
			<DropdownMenu.Root>
				<DropdownMenu.Trigger class="btn-secondary">{m.export_menu()}</DropdownMenu.Trigger>
				<DropdownMenu.Portal>
					<DropdownMenu.Content
						align="end"
						sideOffset={4}
						class="z-50 w-48 rounded-lg border border-border bg-surface p-1 text-sm text-text shadow-raised"
					>
						{#each EXPORTS as [kind, label] (kind)}
							<DropdownMenu.Item class="menu-item">
								{#snippet child({ props })}
									<a {...props} href="/fe-api/compliance-assessments/{data.obj.id}/export/{kind}/" download>
										{label()}
									</a>
								{/snippet}
							</DropdownMenu.Item>
						{/each}
					</DropdownMenu.Content>
				</DropdownMenu.Portal>
			</DropdownMenu.Root>
			{#if data.canViewAssignments}
				<a class="btn-secondary" href="/compliance-assessments/{data.obj.id}/assignments">{m.asg_title()}</a>
			{/if}
			{#if data.canAssess && data.inferSources.length}
				<button type="button" class="btn-secondary" onclick={openInfer}>{m.infer_open()}</button>
			{/if}
			{#if canChange && data.obj.status !== 'done'}
				<form method="POST" action="?/done" {@attach fromAction(enhance, () => saved(m.updated()))}>
					<button type="submit" class="btn-secondary">{m.ca_mark_done()}</button>
				</form>
			{/if}
			{#if rights.lock}
				<form method="POST" action="?/lock" {@attach fromAction(enhance, () => saved(m.updated()))}>
					<button type="submit" class="btn-secondary">{m.ca_lock()}</button>
				</form>
			{/if}
			{#if rights.unlock}
				<form method="POST" action="?/unlock" {@attach fromAction(enhance, () => saved(m.updated()))}>
					<button type="submit" class="btn-secondary">{m.ca_unlock()}</button>
				</form>
			{/if}
		{/snippet}

		{#if locked}
			<p role="status" class="card px-4 py-3 text-sm text-text-muted">{m.ca_locked_notice()}</p>
		{/if}
		{#if actionError}
			<ErrorBanner messages={actionError} />
		{/if}

		<section aria-labelledby="metrics-heading" class="card">
			<h2 id="metrics-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
				{m.ca_results_title()}
			</h2>
			{#if data.metrics}
				<AuditMetrics figures={data.metrics as unknown as AuditFigures} results={data.results} />
			{:else}
				<div class="p-4">
					<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
				</div>
			{/if}
		</section>

		{#if data.reviews.length || data.reviewsFailed || (data.obj.reviewers as Ref[] | undefined)?.length}
			<section aria-labelledby="reviews-heading" class="card">
				<h2 id="reviews-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
					{m.rv_title()}
				</h2>
				{#if data.reviewsFailed}
					<div class="p-4">
						<ErrorBanner
							messages={m.load_failed()}
							onretry={() => goto(page.url.href, { refreshAll: true })}
						/>
					</div>
				{:else if data.reviews.length}
					<div class="relative overflow-x-auto">
						<table class="w-full text-left text-sm">
							<thead class="border-b border-border bg-page text-text-muted">
								<tr>
									<th scope="col" class="h-10 px-4 font-medium">{m.rv_reviewer()}</th>
									<th scope="col" class="h-10 px-4 font-medium">{m.f_state()}</th>
									<th scope="col" class="h-10 px-4 font-medium">{m.f_observation()}</th>
									<th scope="col" class="h-10 px-4 font-medium">{m.rv_decided()}</th>
								</tr>
							</thead>
							<tbody>
								{#each data.reviews as review (review.id)}
									<tr class="border-b border-border align-top last:border-0">
										<td class="px-4 py-3 text-text">{(review.reviewer as Ref | null)?.str ?? m.none()}</td>
										<td class="px-4 py-3">
											<StatusBadge value={String(review.state)} label={reviewStateLabel(review.state)} />
										</td>
										<td class="px-4 py-3 break-words whitespace-pre-line text-text">
											{review.observation || m.none()}
										</td>
										<td class="px-4 py-3 whitespace-nowrap text-text">
											{review.decided_at ? formatDate(review.decided_at) : m.none()}
										</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				{:else}
					<EmptyState title={m.empty_title({ name: m.rv_title().toLowerCase() })} body={m.rv_empty()} />
				{/if}
			</section>
		{/if}

		{#if data.canSeeShares}
			<AuditShares
				shares={data.shares}
				failed={data.sharesFailed}
				canShare={data.canShare}
				form={form as Record<string, unknown> | null}
			/>
		{/if}

		{#if data.groups.length}
			<section aria-labelledby="groups-heading" class="card">
				<div class="flex flex-wrap items-center gap-3 px-4 py-3">
					<h2 id="groups-heading" class="text-base font-semibold text-text">{m.ca_groups_title()}</h2>
					<span class="flex-1 text-sm text-text-muted">{savedGroups || m.none()}</span>
					<button
						type="button"
						class="btn-secondary h-8"
						aria-expanded={groupsOpen}
						aria-controls="groups-form"
						onclick={() => (groupsOpen = !groupsOpen)}
					>
						{groupsOpen ? m.close() : canChange ? m.ca_groups_change() : m.view()}
					</button>
				</div>
				<form
					id="groups-form"
					hidden={!groupsOpen}
					method="POST"
					action="?/groups"
					class="flex flex-col gap-4 border-t border-border p-4"
					{@attach fromAction(enhance, () => () => {
						savingGroups = true;
						return async ({ result, update }) => {
							savingGroups = false;
							if (result.type === 'success') toast.success(m.updated());
							// No form reset (D-12): it unticked every box while chosenGroups kept the saved
							// choice, so the next save sent whatever was ticked after it: often nothing.
							await update({ reset: false });
						};
					})}
				>
					<p class="text-sm text-text-muted">{m.ca_groups_hint()}</p>
					<fieldset disabled={!canChange} class="flex flex-wrap gap-x-6 gap-y-2">
						<legend class="sr-only">{m.ca_groups_title()}</legend>
						{#each data.groups as group (group.ref_id)}
							<label class="flex items-center gap-2 text-sm font-medium text-text">
								<input
									type="checkbox"
									name="group"
									value={group.ref_id}
									class="size-4 rounded-sm border-border-input accent-primary"
									bind:group={chosenGroups}
								/>
								{group.name}
							</label>
						{/each}
					</fieldset>
					{#if canChange}
						<div class="flex justify-end">
							<button type="submit" class="btn-primary" disabled={savingGroups}>
								{savingGroups ? m.saving() : m.save()}
							</button>
						</div>
					{/if}
				</form>
			</section>
		{/if}

		<div class="grid grid-cols-1 gap-6 lg:grid-cols-[16rem_1fr]">
			<nav aria-labelledby="sections-heading" class="card self-start">
				<h2 id="sections-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
					{m.ca_sections_title()}
				</h2>
				<ul>
					{#each (data.sections ?? []).filter((s) => shownIds.has(s.node.id)) as section (section.node.id)}
						{@render sectionLink(section, counts(section))}
					{/each}
				</ul>
			</nav>

			<section aria-labelledby="requirements-heading" class="card min-w-0">
				<h2
					id="requirements-heading"
					class="border-b border-border px-4 py-3 text-base font-semibold text-text"
				>
					{m.ca_requirements_title()}
				</h2>
				<div class="flex flex-wrap items-end gap-3 border-b border-border p-4">
					<div class="w-full sm:w-64">
						<label class="sr-only" for="requirement-search">{m.ca_search_label()}</label>
						<input
							id="requirement-search"
							type="search"
							class="input"
							placeholder={m.ca_search_label()}
							bind:value={search}
						/>
					</div>
					<div>
						<label class="sr-only" for="result-filter">{m.filter_by({ name: m.ca_result() })}</label>
						<select id="result-filter" class="input w-44" bind:value={resultFilter}>
							<option value="">{m.ca_result()}</option>
							{#each data.results as option (option.value)}
								<option value={option.value}>{option.label}</option>
							{/each}
						</select>
					</div>
					<div class="flex h-9 items-center">
						<Checkbox name="show-unselected" label={m.ca_show_unselected()} bind:checked={showUnselected} />
					</div>
					{#if resultFilter}
						<ul class="flex w-full flex-wrap items-center gap-2" aria-label={m.active_filters()}>
							<li
								class="inline-flex h-7 items-center gap-1 rounded-sm bg-primary-subtle px-2 text-sm text-primary-hover"
							>
								{m.ca_result()}: {resultLabel(resultFilter)}
								<button
									type="button"
									class="inline-flex size-6 cursor-pointer items-center justify-center rounded-sm hover:bg-surface"
									aria-label="{m.remove()} {m.ca_result()}"
									onclick={() => (resultFilter = '')}
								>
									×
								</button>
							</li>
						</ul>
					{/if}
				</div>
				{#if resultError}
					<div class="border-b border-border p-4"><ErrorBanner messages={resultError} /></div>
				{/if}

				{#if !data.sections}
					<div class="p-4">
						<ErrorBanner
							messages={m.load_failed()}
							onretry={() => goto(page.url.href, { refreshAll: true })}
						/>
					</div>
				{:else if shown.length === 0}
					<EmptyState
						title={m.empty_title({ name: m.ca_requirements_title().toLowerCase() })}
						body={m.empty_filtered()}
					/>
				{:else}
					<!-- One table: its column headings once, each section a group of rows under its own heading row. -->
					<div class="relative overflow-x-auto">
						<table class="w-full text-left text-sm">
							<thead class="border-b border-border bg-page text-text-muted">
								<tr>
									<th scope="col" class="h-10 px-4 font-medium">{m.ca_requirement()}</th>
									<th scope="col" class="h-10 w-52 px-4 font-medium">{m.ca_result()}</th>
									<th scope="col" class="h-10 px-4 font-medium">{m.f_status()}</th>
									<th scope="col" class="h-10 px-4 font-medium">{m.metric_score()}</th>
								</tr>
							</thead>
							{#each shown as section (section.node.id)}
								<tbody>
									<tr class="border-b border-border bg-page/60">
										<th
											id="section-{section.node.id}"
											scope="colgroup"
											colspan="4"
											class="h-10 scroll-mt-4 px-4 font-heading text-sm font-semibold text-text"
										>
											{section.node.ref_id}
											{section.node.name}
										</th>
									</tr>
									{#each section.rows as row (row.node.id)}
										{@render requirementRow(row, row.node.assessment)}
									{/each}
								</tbody>
							{/each}
						</table>
					</div>
				{/if}
			</section>
		</div>
	</DetailView>
{/key}

{#snippet sectionLink(section: AuditSection, c: { done: number; total: number })}
	<li class="border-b border-border last:border-0">
		<a
			class="flex items-center justify-between gap-2 px-4 py-2 text-sm text-text hover:bg-page"
			href="#section-{section.node.id}"
		>
			<span>{section.node.ref_id} {section.node.name}</span>
			<span class="text-text-muted">{m.ca_section_count({ done: c.done, total: c.total })}</span>
		</a>
	</li>
{/snippet}

{#snippet requirementRow(row: Row, ra: Row['node']['assessment'])}
	<tr class="border-b border-border last:border-0 {ra && !ra.selected ? 'text-text-muted' : ''}">
		<td class="h-11 px-4 {INDENT[row.level] ?? INDENT[3]}">
			{#if row.node.assessable && ra}
				<a class="link" href="/requirement-assessments/{ra.id}">
					<span class="font-medium">{row.node.ref_id}</span>
					{row.node.name}
				</a>
				{#if !ra.selected}<span class="text-text-muted"> · {m.ca_not_selected()}</span>{/if}
				{#if ra.inferred}<span class="text-text-muted"> · {m.ca_inferred()}</span>{/if}
			{:else}
				<span class="font-semibold text-text">{row.node.ref_id} {row.node.name}</span>
			{/if}
		</td>
		<td class="h-11 px-4">
			{#if row.node.assessable && ra}
				{#if data.canAssess}
					<form
						method="POST"
						action="?/result"
						{@attach fromAction(enhance, () => () => async ({ formElement, result, update }) => {
							if (result.type === 'success') toast.success(m.updated());
							else formElement.reset();
							await update({ reset: false });
						})}
					>
						<input type="hidden" name="id" value={ra.id} />
						<label class="sr-only" for="result-{ra.id}">
							{m.ca_result_for({ name: `${row.node.ref_id} ${row.node.name}` })}
						</label>
						<select
							id="result-{ra.id}"
							name="result"
							class="input"
							onchange={(e) => e.currentTarget.form?.requestSubmit()}
						>
							{#each data.results as option (option.value)}
								<option value={option.value} selected={option.value === ra.result}>{option.label}</option>
							{/each}
						</select>
					</form>
				{:else}
					<ResultBadge result={ra.result} label={resultLabel(ra.result)} />
				{/if}
			{/if}
		</td>
		<td class="h-11 px-4 text-text">
			{#if ra && row.node.assessable}
				<StatusBadge value={ra.status} label={statusLabel(ra.status)} />
			{/if}
		</td>
		<td class="h-11 px-4 text-text">
			{#if ra && row.node.assessable}{ra.is_scored && ra.score !== null ? ra.score : m.none()}{/if}
		</td>
	</tr>
{/snippet}

<form
	method="POST"
	action="?/done"
	class="hidden"
	bind:this={forceForm}
	{@attach fromAction(enhance, () => () => {
		forcing = true;
		forceError = null;
		return async ({ result, update }) => {
			forcing = false;
			if (result.type === 'success') {
				confirmOpen = false;
				toast.success(m.updated());
			} else if (result.type === 'failure') {
				// Shown in the dialog, which stays open (as the delete dialog does).
				const body = result.data as Record<string, unknown> | undefined;
				forceError = String(body?.actionError ?? body?.doneBlocked ?? m.error_403_body());
				return;
			}
			await update();
		};
	})}
>
	<input type="hidden" name="force" value="true" />
</form>

{#if data.myReview}
	<ModalFrame
		bind:open={verdictOpen}
		title={verdict === 'validate' ? m.rv_validate() : m.rv_request_changes()}
		description={verdict === 'validate' ? m.rv_validate_body() : m.rv_changes_body()}
	>
		<form
			method="POST"
			action="?/review"
			class="flex flex-col gap-4"
			{@attach fromAction(enhance, () => () => {
				verdictBusy = true;
				verdictError = null;
				return async ({ result, update }) => {
					verdictBusy = false;
					if (result.type === 'success') {
						verdictOpen = false;
						toast.success(m.updated());
					} else if (result.type === 'failure') {
						const d = result.data as Record<string, unknown> | undefined;
						verdictError = String(d?.reviewError ?? d?.actionError ?? m.error_403_body());
						return;
					}
					await update();
				};
			})}
		>
			{#if verdictError}<ErrorBanner messages={verdictError} />{/if}
			<input type="hidden" name="id" value={data.myReview.id} />
			<input type="hidden" name="verdict" value={verdict} />
			<TextArea
				name="observation"
				label={m.f_observation()}
				maxlength={5000}
				required={verdict === 'request-changes'}
			/>
			<div class="flex justify-end gap-2">
				<button type="button" class="btn-secondary" onclick={() => (verdictOpen = false)}>
					{m.cancel()}
				</button>
				<button type="submit" class="btn-primary" disabled={verdictBusy}>
					{verdictBusy ? m.saving() : verdict === 'validate' ? m.rv_validate() : m.rv_request_changes()}
				</button>
			</div>
		</form>
	</ModalFrame>
{/if}

<ModalFrame bind:open={inferOpen} title={m.infer_title()} description={m.infer_body()}>
	<form
		method="POST"
		action="?/infer"
		class="flex flex-col gap-4"
		{@attach fromAction(enhance, () => () => {
			inferBusy = true;
			inferError = null;
			return async ({ result, update }) => {
				inferBusy = false;
				if (result.type === 'success') {
					const outcome = result.data?.inferOutcome as InferOutcome | undefined;
					if (outcome && !outcome.applied) {
						inferPreview = outcome;
						return;
					}
					inferOpen = false;
					toast.success(m.infer_done({ count: outcome?.changes.length ?? 0 }));
				} else if (result.type === 'failure') {
					inferError = String(
						(result.data as Record<string, unknown> | undefined)?.inferError ?? m.error_403_body()
					);
					return;
				}
				await update();
			};
		})}
	>
		{#if inferError}<ErrorBanner messages={inferError} />{/if}
		<Select
			name="source"
			label={m.infer_source()}
			options={[{ value: '', label: m.infer_source_placeholder() }, ...inferOptions]}
			required
			bind:value={inferSource}
		/>
		{#if inferPreview}
			<section aria-labelledby="infer-preview" class="flex flex-col gap-2" aria-live="polite">
				<h3 id="infer-preview" class="text-sm font-semibold text-text">
					{m.infer_preview_count({ count: inferPreview.changes.length })}
				</h3>
				{#if inferPreview.changes.length}
					<ul class="max-h-56 overflow-y-auto text-sm">
						{#each inferPreview.changes as change (change.requirement_assessment)}
							<li class="flex items-center justify-between gap-2 border-b border-border py-1.5 last:border-0">
								<span class="text-text">{[change.ref_id, change.name].filter(Boolean).join(' ')}</span>
								<ResultBadge result={change.to} label={resultLabel(change.to)} />
							</li>
						{/each}
					</ul>
				{/if}
				{#if inferPreview.kept_manual}
					<p class="text-sm text-text-muted">{m.infer_kept_manual({ count: inferPreview.kept_manual })}</p>
				{/if}
			</section>
		{/if}
		<div class="flex justify-end gap-2">
			<button type="button" class="btn-secondary" onclick={() => (inferOpen = false)}>{m.cancel()}</button>
			{#if inferPreview && inferPreview.changes.length}
				<button
					type="submit"
					name="dry"
					value="false"
					class="btn-primary"
					disabled={inferBusy || !inferSource}
				>
					{inferBusy ? m.saving() : m.infer_apply({ count: inferPreview.changes.length })}
				</button>
			{:else}
				<button
					type="submit"
					name="dry"
					value="true"
					class="btn-primary"
					disabled={inferBusy || !inferSource}
				>
					{inferBusy ? m.loading() : m.infer_preview()}
				</button>
			{/if}
		</div>
	</form>
</ModalFrame>

<ConfirmModal
	bind:open={confirmOpen}
	title={m.ca_done_anyway_title()}
	body="{form && 'doneBlocked' in form ? String(form.doneBlocked) : ''} {m.ca_done_anyway_body()}"
	confirmLabel={m.ca_mark_done()}
	error={forceError}
	busy={forcing}
	onconfirm={() => forceForm?.requestSubmit()}
/>
