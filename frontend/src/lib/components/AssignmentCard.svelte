<script lang="ts">
	import type { Snippet } from 'svelte';
	import { m } from '#lib/paraglide/messages.js';
	import AssignmentStatusBadge from './AssignmentStatusBadge.svelte';
	import { formatDate, formatPercent } from '#lib/utils/format.ts';
	import type { Assignment, AssignmentEvent } from '#lib/utils/assignments.ts';
	import type { Choice } from '#lib/types.ts';

	/**
	 * One assignment (Spec §11.3 items 4–5): status, assignees, progress, the reviewer's notes,
	 * its requirements and, when given, its history. Buttons come from the page.
	 */
	let {
		assignment,
		title,
		statuses,
		events,
		actions
	}: {
		assignment: Assignment;
		title: string;
		statuses: Choice[];
		events?: AssignmentEvent[] | null;
		actions?: Snippet;
	} = $props();

	const statusLabel = (value: string) => statuses.find((s) => s.value === value)?.label ?? value;
	const headingId = $derived(`assignment-${assignment.id}`);
</script>

<article aria-labelledby={headingId} class="card">
	<div class="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
		<h2 id={headingId} class="flex-1 text-base font-semibold text-text">{title}</h2>
		<AssignmentStatusBadge status={assignment.status} label={statusLabel(assignment.status)} />
	</div>
	<div class="flex flex-col gap-4 p-4">
		{#if assignment.notes}
			<div class="rounded-sm border border-border bg-page p-3 text-sm text-text">
				<p class="font-semibold">{m.asg_notes_title()}</p>
				<p class="mt-1 break-words whitespace-pre-line">{assignment.notes}</p>
			</div>
		{/if}
		<dl class="grid grid-cols-1 gap-x-6 gap-y-4 text-sm sm:grid-cols-[12rem_1fr]">
			<dt class="font-medium text-text-muted">{m.asg_assignees()}</dt>
			<dd class="text-text">{assignment.assignees.map((a) => a.str).join(', ') || m.none()}</dd>
			{#if assignment.teams?.length}
				<dt class="font-medium text-text-muted">{m.asg_teams()}</dt>
				<dd class="text-text">{assignment.teams.map((t) => t.str).join(', ')}</dd>
			{/if}
			<dt class="font-medium text-text-muted">{m.f_framework()}</dt>
			<dd class="text-text">{assignment.framework?.str ?? m.none()}</dd>
			<dt class="font-medium text-text-muted">{m.asg_updated()}</dt>
			<dd class="text-text">{formatDate(assignment.updated_at)}</dd>
			<dt class="font-medium text-text-muted">{m.metric_progress()}</dt>
			<dd class="flex items-center gap-3 text-text">
				<span aria-hidden="true" class="flex h-3 w-32 overflow-hidden rounded-sm bg-page">
					<span class="bg-primary" style:width="{assignment.progress}%"></span>
				</span>
				{m.asg_progress({
					done: assignment.assessed_count,
					total: assignment.requirements_count,
					percent: formatPercent(assignment.progress)
				})}
			</dd>
		</dl>
		<div>
			<h3 class="mb-2 text-sm font-semibold text-text">
				{m.asg_requirements({ count: assignment.requirements_count })}
			</h3>
			<ul class="flex flex-col gap-1 text-sm">
				{#each assignment.requirement_assessments as item (item.id)}
					<li><a class="link" href="/requirement-assessments/{item.id}">{item.str}</a></li>
				{/each}
			</ul>
		</div>
		{#if events?.length}
			<details class="text-sm">
				<summary class="cursor-pointer font-semibold text-text">
					{m.asg_history({ count: events.length })}
				</summary>
				<ol class="mt-2 flex flex-col gap-2 border-l border-border pl-4">
					{#each events as event (event.id)}
						<li>
							<p class="text-text">
								{m.asg_event({
									status: statusLabel(event.event_type),
									actor: event.event_actor?.str ?? m.none()
								})}
								<span class="text-text-muted">· {formatDate(event.created_at)}</span>
							</p>
							{#if event.event_notes}
								<p class="mt-1 break-words whitespace-pre-line text-text-muted">{event.event_notes}</p>
							{/if}
						</li>
					{/each}
				</ol>
			</details>
		{/if}
	</div>
	{#if actions}
		<div class="flex flex-wrap justify-end gap-2 border-t border-border px-4 py-3">{@render actions()}</div>
	{/if}
</article>
