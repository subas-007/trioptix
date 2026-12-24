<script lang="ts" module>
	export interface QuestionChoice {
		id: string;
		label: string;
		result?: string;
		score?: number;
	}
	export interface Question {
		id: string;
		text: string;
		type: 'single' | 'multiple' | 'text';
		choices?: QuestionChoice[];
	}
	export type Answers = Record<string, string | string[]>;
</script>

<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import Checkbox from '#lib/components/fields/Checkbox.svelte';
	import SegmentedControl from '#lib/components/fields/SegmentedControl.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';

	/** R2-4: a requirement's questions, answered in place; the answers post as one JSON field. */
	let {
		questions,
		answers = $bindable({}),
		name = 'answers_json',
		disabled = false,
		local = [],
		onremove,
		errors
	}: {
		questions: Question[];
		answers?: Answers;
		name?: string;
		disabled?: boolean;
		/** Ids of the audit's own questions (they can be removed). */
		local?: string[];
		onremove?: (id: string) => void;
		errors?: string[] | null;
	} = $props();

	const set = (id: string, value: string | string[]) => {
		answers = { ...answers, [id]: value };
	};
	const picked = (id: string) => {
		const a = answers[id];
		return Array.isArray(a) ? a : [];
	};
	const toggle = (id: string, choice: string, on: boolean) => {
		const now = picked(id).filter((c) => c !== choice);
		set(id, on ? [...now, choice] : now);
	};
</script>

<input type="hidden" {name} value={JSON.stringify(answers)} />
<ol class="flex flex-col gap-5">
	{#each questions as q, i (q.id)}
		<li class="flex flex-col gap-2">
			<div class="flex items-start gap-2">
				<div class="flex-1">
					{#if q.type === 'single'}
						<SegmentedControl
							name="answer-{q.id}"
							label="{i + 1}. {q.text}"
							options={(q.choices ?? []).map((c) => ({ value: c.id, label: c.label }))}
							{disabled}
							bind:value={() => String(answers[q.id] ?? ''), (v) => set(q.id, v ?? '')}
						/>
					{:else if q.type === 'multiple'}
						<fieldset {disabled} class="flex flex-col gap-2">
							<legend class="label">{i + 1}. {q.text}</legend>
							{#each q.choices ?? [] as c (c.id)}
								<Checkbox
									name="answer-{q.id}-{c.id}"
									label={c.label}
									bind:checked={() => picked(q.id).includes(c.id), (on) => toggle(q.id, c.id, on)}
								/>
							{/each}
						</fieldset>
					{:else}
						<fieldset {disabled}>
							<TextArea
								name="answer-{q.id}"
								label="{i + 1}. {q.text}"
								bind:value={() => String(answers[q.id] ?? ''), (v) => set(q.id, String(v ?? ''))}
							/>
						</fieldset>
					{/if}
				</div>
				{#if local.includes(q.id) && onremove && !disabled}
					<button
						type="button"
						class="btn-ghost h-8 text-danger-text hover:text-danger-text"
						aria-label={m.q_remove({ text: q.text })}
						onclick={() => onremove(q.id)}
					>
						{m.remove()}
					</button>
				{/if}
			</div>
		</li>
	{/each}
</ol>
{#if errors?.length}<p class="field-error">{errors.join(' ')}</p>{/if}
