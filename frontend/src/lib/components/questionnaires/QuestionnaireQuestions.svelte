<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import InlineDrawer from '#lib/components/InlineDrawer.svelte';
	import QuestionAddForm from '#lib/components/QuestionAddForm.svelte';
	import type { Question } from '#lib/components/QuestionAnswers.svelte';
	import { drawers, toggleDrawer } from '#lib/utils/drawers.svelte.ts';

	/** R3-2: a questionnaire's questions (R2-4 format): listed, removed one by one, added below. */
	let { questions, canChange }: { questions: Question[]; canChange: boolean } = $props();
	const ADD = 'questionnaire-question-drawer';
	const RESULTS = $derived([
		{ value: 'compliant', label: m.qr_res_compliant() },
		{ value: 'partially_compliant', label: m.qr_res_partial() },
		{ value: 'non_compliant', label: m.qr_res_non_compliant() },
		{ value: 'not_applicable', label: m.qr_res_not_applicable() }
	]);
	const typeLabel: Record<Question['type'], () => string> = {
		single: () => m.q_type_single(),
		multiple: () => m.q_type_multiple(),
		text: () => m.q_type_text()
	};
	const without = (id: string) => JSON.stringify(questions.filter((q) => q.id !== id));
</script>

<section aria-labelledby="qf-questions" class="card">
	<div class="flex flex-wrap items-start justify-between gap-4 border-b border-border px-4 py-3">
		<div>
			<h2 id="qf-questions" class="text-base font-semibold text-text">{m.qf_questions_title()}</h2>
			<p class="mt-1 text-sm text-text-muted">{m.qf_questions_hint()}</p>
		</div>
		{#if canChange}
			<button
				type="button"
				class="btn-secondary"
				aria-expanded={drawers.active === ADD}
				aria-controls={ADD}
				onclick={() => toggleDrawer(ADD)}
			>
				{m.q_add()}
			</button>
		{/if}
	</div>
	{#if canChange}
		<InlineDrawer id={ADD} title={m.q_add()} description={m.qf_add_body()}>
			{#snippet children({ close })}
				<QuestionAddForm
					action="?/questions"
					existing={questions}
					taken={questions.map((q) => q.id)}
					results={RESULTS}
					oncancel={close}
					ondone={close}
				/>
			{/snippet}
		</InlineDrawer>
	{/if}
	{#if questions.length === 0}
		<EmptyState title={m.qf_no_questions()} body={m.qf_questions_hint()} />
	{:else}
		<ol class="flex flex-col divide-y divide-border">
			{#each questions as q, i (q.id)}
				<li class="flex items-start gap-4 px-4 py-3">
					<div class="flex-1">
						<p class="text-sm font-medium text-text">{i + 1}. {q.text}</p>
						<p class="mt-1 text-xs text-text-muted">
							{typeLabel[q.type]()}{#if q.choices?.length}: {q.choices
									.map((c) => c.label + (c.score !== undefined ? ` (${c.score})` : ''))
									.join(' · ')}{/if}
						</p>
					</div>
					{#if canChange}
						<form
							method="POST"
							action="?/questions"
							{@attach fromAction(enhance, () => () => async ({ result, update }) => {
								if (result.type === 'success') toast.success(m.qf_question_removed());
								await update();
							})}
						>
							<input type="hidden" name="local_questions" value={without(q.id)} />
							<button
								type="submit"
								class="btn-ghost h-8 text-danger-text hover:text-danger-text"
								aria-label={m.q_remove({ text: q.text })}
							>
								{m.remove()}
							</button>
						</form>
					{/if}
				</li>
			{/each}
		</ol>
	{/if}
</section>
