<script lang="ts">
	import type { Choice } from '#lib/types.ts';

	/** One choice out of a few, as a row of segments (a radio group: arrow keys move between them). */
	let {
		name,
		label,
		options,
		value = $bindable(),
		errors,
		hint,
		required = false,
		disabled = false
	}: {
		name: string;
		label: string;
		options: Choice[];
		value?: string | null;
		errors?: string[] | null;
		hint?: string;
		required?: boolean;
		disabled?: boolean;
	} = $props();
	// Unique per instance: a dialog field never shares an id with the page form behind it (D-17).
	const uid = $props.id();
	const id = $derived(`f-${name}-${uid}`);
	const invalid = $derived(Boolean(errors?.length));
	const describedBy = $derived(
		[hint ? `${id}-hint` : '', invalid ? `${id}-error` : ''].filter(Boolean).join(' ') || undefined
	);
</script>

<fieldset aria-describedby={describedBy} {disabled}>
	<legend class="label">
		{label}{#if required}<span aria-hidden="true" class="text-danger-text"> *</span>{/if}
	</legend>
	<div
		class="inline-flex flex-wrap overflow-hidden rounded-md border {invalid
			? 'border-danger'
			: 'border-border-input'}"
	>
		{#each options as option (option.value)}
			<label
				class="inline-flex h-9 cursor-pointer items-center border-r border-border-input px-3 text-sm text-text last:border-r-0 hover:bg-page has-checked:bg-primary-subtle has-checked:font-medium has-checked:text-primary-hover has-focus-visible:outline-2 has-focus-visible:-outline-offset-2 has-focus-visible:outline-primary has-disabled:cursor-not-allowed has-disabled:opacity-60"
			>
				<input type="radio" class="sr-only" {name} value={option.value} bind:group={value} />
				{option.label}
			</label>
		{/each}
	</div>
	{#if hint}<p id="{id}-hint" class="hint">{hint}</p>{/if}
	{#if invalid}<p id="{id}-error" class="field-error">{errors?.join(' ')}</p>{/if}
</fieldset>
