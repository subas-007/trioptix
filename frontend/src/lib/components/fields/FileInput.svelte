<script lang="ts">
	import type { FieldGuide } from '#lib/utils/fieldHelp.ts';
	import type { HTMLInputAttributes } from 'svelte/elements';
	import FieldShell from './FieldShell.svelte';

	/** A file picker through the shared field shell (Spec §11.2 `FileInput`). */
	let {
		name,
		label,
		files = $bindable(),
		errors,
		hint,
		guide,
		required = false,
		accept,
		...rest
	}: {
		name: string;
		label: string;
		files?: FileList | null;
		errors?: string[] | null;
		hint?: string;
		/** Field Help (release 2): the expected type, format and checks. */
		guide?: FieldGuide;
		required?: boolean;
		accept?: string;
	} & Omit<HTMLInputAttributes, 'type' | 'value' | 'files'> = $props();
	// Unique per instance: a dialog field never shares an id with the page form behind it (D-17).
	const uid = $props.id();
	const id = $derived(`f-${name}-${uid}`);
</script>

<FieldShell {id} {label} {required} {hint} {errors} {guide}>
	{#snippet children({ describedBy, invalid })}
		<input
			{id}
			{name}
			type="file"
			{accept}
			class="input file:mr-3 file:h-7 file:cursor-pointer file:rounded-sm file:border-0 file:bg-primary-subtle file:px-2 file:text-sm file:text-primary-hover"
			bind:files
			aria-required={required || undefined}
			aria-invalid={invalid || undefined}
			aria-describedby={describedBy}
			{...rest}
		/>
	{/snippet}
</FieldShell>
