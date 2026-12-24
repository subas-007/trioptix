<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance as kitEnhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { superForm } from 'sveltekit-superforms';
	import { zodClient as zod4Client } from 'sveltekit-superforms/adapters/zod4';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import AssignmentCard from '#lib/components/AssignmentCard.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import ConfirmModal from '#lib/components/Modals/ConfirmModal.svelte';
	import ModalFrame from '#lib/components/Modals/ModalFrame.svelte';
	import AutocompleteSelect from '#lib/components/fields/AutocompleteSelect.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import { actionLabel, type Assignment, type TransitionAction } from '#lib/utils/assignments.ts';
	import { getModel, labelOf } from '#lib/utils/crud.ts';
	import { formatDate } from '#lib/utils/format.ts';
	import type { AuditSection } from '#lib/utils/tree.ts';
	import { assignmentSchema } from './schema.ts';

	/** Assignments of one audit (Spec §11.3 item 4): create, follow and move them through review. */
	let { data, form: result } = $props();

	// svelte-ignore state_referenced_locally
	const { form, errors, message, enhance, submitting } = superForm(data.form, {
		validators: zod4Client(assignmentSchema),
		dataType: 'form',
		invalidateAll: true,
		onUpdated({ form: f }) {
			if (f.message?.type === 'success') toast.success(f.message.text);
		}
	});

	const usersDef = getModel('users')!;
	const PRIMARY: TransitionAction[] = ['start', 'submit', 'close'];
	const INDENT = ['', 'pl-8', 'pl-12', 'pl-16'];
	const requirementErrors = $derived($errors.requirement_assessments?._errors?.join(' ') ?? '');
	const actionError = $derived(result && 'actionError' in result ? String(result.actionError) : null);
	const actionId = $derived(result && 'actionId' in result ? String(result.actionId) : '');
	const drafts = $derived(
		(data.cards ?? []).filter((c) => c.assignment.status === 'draft').map((c) => c.assignment.id)
	);
	// FR-ASG-02: a requirement in an open assignment cannot join another one.
	const taken = $derived(
		new Set(
			(data.cards ?? [])
				.filter((c) => c.assignment.status !== 'closed')
				.flatMap((c) => c.assignment.requirement_assessments.map((r) => r.id))
		)
	);

	let notesOpen = $state(false);
	let notesFor = $state('');
	let notesBusy = $state(false);
	let notesError = $state<string | null>(null);
	let deleteOpen = $state(false);
	let deleteFor = $state('');
	let deleting = $state(false);
	let deleteError = $state<string | null>(null);
	let deleteForm = $state<HTMLFormElement | null>(null);

	type Row = AuditSection['rows'][number];

	const cardTitle = (a: Assignment) => m.asg_card_title({ date: formatDate(a.created_at) });

	const done = (text: string) => () => {
		return async ({ result, update }: { result: { type: string }; update: () => Promise<void> }) => {
			if (result.type === 'success') toast.success(text);
			await update();
		};
	};
</script>

<div class="flex max-w-4xl flex-col gap-6">
	{#if data.audit.is_locked}
		<p role="status" class="card px-4 py-3 text-sm text-text-muted">{m.ca_locked_notice()}</p>
	{/if}
	{#if actionError && !actionId}
		<ErrorBanner messages={actionError} />
	{/if}

	<section aria-labelledby="assignments-heading" class="card">
		<div class="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
			<h2 id="assignments-heading" class="flex-1 text-base font-semibold text-text">
				{m.asg_title()}
			</h2>
			{#if data.canTransition && drafts.length}
				<form method="POST" action="?/startAll" {@attach fromAction(kitEnhance, () => done(m.updated()))}>
					{#each drafts as id (id)}<input type="hidden" name="id" value={id} />{/each}
					<button type="submit" class="btn-secondary">{m.asg_start_all({ count: drafts.length })}</button>
				</form>
			{/if}
			<a class="btn-secondary" href="/compliance-assessments/{data.audit.id}">{m.asg_back_to_audit()}</a>
		</div>
		<p class="px-4 py-3 text-sm text-text-muted">{m.asg_intro()}</p>
	</section>

	{#if data.canCreate}
		<section aria-labelledby="new-assignment-heading" class="card p-6">
			<h2 id="new-assignment-heading" class="text-base font-semibold text-text">{m.asg_new_title()}</h2>
			<p class="mt-1 mb-4 text-sm text-text-muted">{m.asg_new_hint()}</p>
			<form
				method="POST"
				action="?/create"
				novalidate
				class="flex flex-col gap-4"
				{@attach fromAction(enhance)}
			>
				{#if $message?.type === 'error'}<ErrorBanner messages={$message.text} />{/if}
				<AutocompleteSelect
					name="assignees"
					label={m.asg_assignees()}
					multiple
					bind:value={$form.assignees}
					endpoint="/fe-api/users/"
					toOption={(o) => ({ value: String(o.id), label: labelOf(usersDef, o) })}
					errors={$errors.assignees as string[] | undefined}
				/>
				<AutocompleteSelect
					name="teams"
					label={m.asg_teams()}
					multiple
					hint={m.asg_teams_hint()}
					bind:value={$form.teams}
					endpoint="/fe-api/teams/?folder={data.audit.folder}"
					toOption={(o) => ({ value: String(o.id), label: String(o.name) })}
					errors={$errors.teams as string[] | undefined}
				/>
				<fieldset
					class="flex flex-col"
					aria-describedby="requirements-hint{requirementErrors ? ' requirements-error' : ''}"
				>
					<legend class="label">
						{m.ca_requirements_title()}<span aria-hidden="true" class="text-danger-text"> *</span>
					</legend>
					<p id="requirements-hint" class="hint">{m.asg_requirements_hint()}</p>
					{#if requirementErrors}
						<p id="requirements-error" class="field-error">{requirementErrors}</p>
					{/if}
					{#if !data.sections}
						<div class="mt-2">
							<ErrorBanner
								messages={m.load_failed()}
								onretry={() => goto(page.url.href, { refreshAll: true })}
							/>
						</div>
					{:else}
						<div class="mt-2 max-h-96 overflow-y-auto rounded-sm border border-border">
							{#each data.sections as section (section.node.id)}
								<p class="bg-page px-4 py-3 text-sm font-semibold text-text">
									{section.node.ref_id}
									{section.node.name}
								</p>
								<ul class="flex flex-col">
									{#each section.rows as row (row.node.id)}
										{@render requirementOption(row, row.node.assessment)}
									{/each}
								</ul>
							{/each}
						</div>
					{/if}
				</fieldset>
				<div class="flex justify-end">
					<button type="submit" class="btn-primary" disabled={$submitting}>
						{$submitting ? m.saving() : m.asg_create()}
					</button>
				</div>
			</form>
		</section>
	{/if}

	{#if !data.cards}
		<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
	{:else if data.cards.length === 0}
		<div class="card">
			<EmptyState title={m.empty_title({ name: m.asg_title().toLowerCase() })} body={m.asg_empty_body()} />
		</div>
	{:else}
		{#each data.cards as card (card.assignment.id)}
			<AssignmentCard
				assignment={card.assignment}
				title={cardTitle(card.assignment)}
				statuses={data.statuses}
				events={card.events}
			>
				{#snippet actions()}
					{@render cardActions(card.assignment)}
				{/snippet}
			</AssignmentCard>
		{/each}
	{/if}
</div>

{#snippet requirementOption(row: Row, ra: Row['node']['assessment'])}
	<li class="border-t border-border first:border-0">
		{#if row.node.assessable && ra}
			<label
				class="flex min-h-10 items-center gap-2 px-4 py-2 text-sm text-text {INDENT[row.level] ??
					INDENT[3]} {taken.has(ra.id) ? 'text-text-muted' : 'cursor-pointer hover:bg-page'}"
			>
				<input
					type="checkbox"
					name="requirement_assessments"
					value={ra.id}
					disabled={taken.has(ra.id)}
					class="size-4 rounded-sm border-border-input accent-primary"
					bind:group={$form.requirement_assessments}
				/>
				<span><span class="font-medium">{row.node.ref_id}</span> {row.node.name}</span>
				{#if taken.has(ra.id)}<span class="text-text-muted">· {m.asg_already_assigned()}</span>{/if}
			</label>
		{:else}
			<p class="px-4 py-2 text-sm font-semibold text-text {INDENT[row.level] ?? INDENT[3]}">
				{row.node.ref_id}
				{row.node.name}
			</p>
		{/if}
	</li>
{/snippet}

{#snippet cardActions(assignment: Assignment)}
	{#if actionError && actionId === assignment.id}
		<div class="w-full"><ErrorBanner messages={actionError} /></div>
	{/if}
	{#if assignment.permissions?.delete}
		<button
			type="button"
			class="btn-danger"
			onclick={() => {
				deleteFor = assignment.id;
				deleteError = null;
				deleteOpen = true;
			}}
		>
			{m.action_delete()}
		</button>
	{/if}
	{#each assignment.permissions?.actions ?? [] as action (action)}
		{#if action === 'request_changes'}
			<button
				type="button"
				class="btn-secondary"
				onclick={() => {
					notesFor = assignment.id;
					notesError = null;
					notesOpen = true;
				}}
			>
				{actionLabel(action)}
			</button>
		{:else}
			<form method="POST" action="?/transition" {@attach fromAction(kitEnhance, () => done(m.updated()))}>
				<input type="hidden" name="id" value={assignment.id} />
				<input type="hidden" name="action" value={action} />
				<button type="submit" class={PRIMARY.includes(action) ? 'btn-primary' : 'btn-secondary'}>
					{actionLabel(action)}
				</button>
			</form>
		{/if}
	{/each}
{/snippet}

<ModalFrame bind:open={notesOpen} title={m.asg_request_changes()} description={m.asg_notes_hint()}>
	<form
		method="POST"
		action="?/transition"
		class="flex flex-col gap-4"
		{@attach fromAction(kitEnhance, () => () => {
			notesBusy = true;
			notesError = null;
			return async ({ result, update }) => {
				notesBusy = false;
				if (result.type === 'success') {
					notesOpen = false;
					toast.success(m.updated());
				} else if (result.type === 'failure') {
					notesError = String((result.data as Record<string, unknown>)?.actionError ?? m.error_403_body());
					return;
				}
				await update();
			};
		})}
	>
		{#if notesError}<ErrorBanner messages={notesError} />{/if}
		<input type="hidden" name="id" value={notesFor} />
		<input type="hidden" name="action" value="request_changes" />
		<TextArea name="notes" label={m.asg_notes_label()} hint={m.asg_notes_limit()} required />
		<div class="flex justify-end gap-2">
			<button type="button" class="btn-secondary" onclick={() => (notesOpen = false)}>{m.cancel()}</button>
			<button type="submit" class="btn-primary" disabled={notesBusy}>
				{notesBusy ? m.saving() : m.asg_request_changes()}
			</button>
		</div>
	</form>
</ModalFrame>

<form
	method="POST"
	action="?/delete"
	class="hidden"
	bind:this={deleteForm}
	{@attach fromAction(kitEnhance, () => () => {
		deleting = true;
		deleteError = null;
		return async ({ result, update }) => {
			deleting = false;
			if (result.type === 'success') {
				deleteOpen = false;
				toast.success(m.asg_deleted());
			} else if (result.type === 'failure') {
				deleteError = String((result.data as Record<string, unknown>)?.actionError ?? m.error_403_body());
				return;
			}
			await update();
		};
	})}
>
	<input type="hidden" name="id" value={deleteFor} />
</form>

<ConfirmModal
	bind:open={deleteOpen}
	title={m.asg_delete_title()}
	body={m.asg_delete_body()}
	confirmLabel={m.action_delete()}
	error={deleteError}
	busy={deleting}
	onconfirm={() => deleteForm?.requestSubmit()}
/>
