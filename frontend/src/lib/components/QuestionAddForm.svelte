<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import type { Question } from '#lib/components/QuestionAnswers.svelte';
	import type { Choice } from '#lib/types.ts';

	/**
	 * R2-4: add one question to this requirement in this audit. The whole list of the audit's own
	 * questions is sent (`local_questions`); the API checks it and recomputes the result.
	 */
	let {
		action,
		existing,
		taken,
		results,
		oncancel,
		ondone
	}: {
		action: string;
		existing: Question[];
		/** Every question id on the requirement (library ones too). */
		taken: string[];
		results: Choice[];
		oncancel: () => void;
		ondone: () => void;
	} = $props();

	type Row = { label: string; result: string; score: string };
	const blank = (): Row => ({ label: '', result: '', score: '' });
	let text = $state('');
	let type = $state<Question['type']>('single');
	let rows = $state<Row[]>([blank(), blank()]);
	let error = $state<string | null>(null);
	let busy = $state(false);

	const types = $derived([
		{ value: 'single', label: m.q_type_single() },
		{ value: 'multiple', label: m.q_type_multiple() },
		{ value: 'text', label: m.q_type_text() }
	]);
	const resultOptions = $derived([
		{ value: '', label: m.q_no_result() },
		...results.filter((r) => r.value !== 'not_assessed')
	]);
	const nextId = (prefix: string, used: string[]) => {
		let n = 1;
		while (used.includes(`${prefix}${n}`)) n += 1;
		return `${prefix}${n}`;
	};
	const question = $derived.by((): Question => {
		const q: Question = { id: nextId('q', taken), text: text.trim(), type };
		if (type !== 'text') {
			q.choices = rows
				.filter((r) => r.label.trim())
				.map((r, i) => ({
					id: `c${i + 1}`,
					label: r.label.trim(),
					...(r.result ? { result: r.result } : {}),
					...(r.score.trim() !== '' && Number.isInteger(Number(r.score)) ? { score: Number(r.score) } : {})
				}));
		}
		return q;
	});
	const payload = $derived(JSON.stringify([...existing, question]));
	const reset = () => {
		text = '';
		type = 'single';
		rows = [blank(), blank()];
		error = null;
	};
</script>

<form
	method="POST"
	{action}
	class="flex flex-col gap-4"
	{@attach fromAction(enhance, () => ({ cancel }) => {
		if (!question.text) {
			error = m.q_text_required();
			cancel();
			return;
		}
		if (type !== 'text' && (question.choices?.length ?? 0) < 2) {
			error = m.q_two_choices();
			cancel();
			return;
		}
		busy = true;
		error = null;
		return async ({ result, update }) => {
			busy = false;
			if (result.type === 'success') {
				toast.success(m.q_added());
				reset();
				ondone();
			} else if (result.type === 'failure') {
				error = String((result.data as Record<string, unknown>)?.actionError ?? m.error_403_body());
				return;
			}
			await update({ reset: false });
		};
	})}
>
	{#if error}<ErrorBanner messages={error} />{/if}
	<input type="hidden" name="local_questions" value={payload} />
	<TextField name="q_text" label={m.q_text()} required maxlength={2000} bind:value={text} />
	<Select name="q_type" label={m.q_type()} options={types} bind:value={type} />
	{#if type !== 'text'}
		<fieldset class="flex flex-col gap-3">
			<legend class="label">{m.q_choices()}</legend>
			<p class="hint">{m.q_choices_hint()}</p>
			{#each rows as row, i (i)}
				<div class="grid gap-2 sm:grid-cols-[1fr_12rem_6rem_auto] sm:items-end">
					<TextField name="c_label_{i}" label={m.q_choice_label({ n: i + 1 })} bind:value={row.label} />
					<Select name="c_result_{i}" label={m.ca_result()} options={resultOptions} bind:value={row.result} />
					<TextField name="c_score_{i}" label={m.metric_score()} inputmode="numeric" bind:value={row.score} />
					<button
						type="button"
						class="btn-ghost h-9"
						disabled={rows.length <= 2}
						aria-label={m.q_remove_choice({ n: i + 1 })}
						onclick={() => (rows = rows.filter((_, j) => j !== i))}
					>
						{m.remove()}
					</button>
				</div>
			{/each}
			<div>
				<button
					type="button"
					class="btn-secondary"
					disabled={rows.length >= 20}
					onclick={() => (rows = [...rows, blank()])}
				>
					{m.q_add_choice()}
				</button>
			</div>
		</fieldset>
	{/if}
	<div class="flex justify-end gap-2">
		<button type="button" class="btn-secondary" onclick={oncancel}>{m.cancel()}</button>
		<button type="submit" class="btn-primary" disabled={busy}>{busy ? m.saving() : m.q_add()}</button>
	</div>
</form>
