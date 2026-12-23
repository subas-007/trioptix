<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import AssignmentCard from '#lib/components/AssignmentCard.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import { isEditable, type Assignment } from '#lib/utils/assignments.ts';

	/** Cards per assignment: answer it ("Open"), read it back ("Review responses"), submit it. */
	let { data, form } = $props();

	const actionError = $derived(form && 'actionError' in form ? String(form.actionError) : null);
	const actionId = $derived(form && 'actionId' in form ? String(form.actionId) : '');
	const title = (a: Assignment) => a.compliance_assessment.str;

	const submitted = () => {
		return async ({ result, update }: { result: { type: string }; update: () => Promise<void> }) => {
			if (result.type === 'success') toast.success(m.asg_submitted());
			await update();
		};
	};
</script>

<div class="flex max-w-4xl flex-col gap-6">
	{#if !data.assignments}
		<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
	{:else if data.assignments.length === 0}
		<div class="card">
			<EmptyState title={m.empty_title({ name: m.asg_title().toLowerCase() })} body={m.asg_mine_empty()} />
		</div>
	{:else}
		{#each data.assignments as assignment (assignment.id)}
			<AssignmentCard {assignment} title={title(assignment)} statuses={data.statuses}>
				{#snippet actions()}
					{#if actionError && actionId === assignment.id}
						<div class="w-full"><ErrorBanner messages={actionError} /></div>
					{/if}
					<a
						class={isEditable(assignment.status) ? 'btn-secondary' : 'btn-primary'}
						href="/compliance-assessments/{assignment.compliance_assessment.id}"
					>
						{isEditable(assignment.status) ? m.asg_open() : m.asg_review_responses()}
					</a>
					{#if isEditable(assignment.status)}
						<form method="POST" action="?/transition" {@attach fromAction(enhance, () => submitted)}>
							<input type="hidden" name="id" value={assignment.id} />
							<input type="hidden" name="action" value="submit" />
							<button type="submit" class="btn-primary">{m.asg_submit()}</button>
						</form>
					{/if}
				{/snippet}
			</AssignmentCard>
		{/each}
	{/if}
</div>
