<script lang="ts">
	import type { FieldGuide } from '#lib/utils/fieldHelp.ts';
	import { m } from '#lib/paraglide/messages.js';
	import type { Choice } from '#lib/types.ts';
	import FieldShell from './FieldShell.svelte';

	let {
		name,
		label,
		value = $bindable(''),
		options,
		errors,
		hint,
		guide,
		required = false
	}: {
		name: string;
		label: string;
		value?: unknown;
		options: Choice[];
		errors?: string[] | null;
		hint?: string;
		/** Field Help (release 2): the expected type, format and checks. */
		guide?: FieldGuide;
		required?: boolean;
	} = $props();
	// Unique per instance: a dialog field never shares an id with the page form behind it (D-17).
	const uid = $props.id();
	const id = $derived(`f-${name}-${uid}`);
</script>

<FieldShell {id} {label} {required} {hint} {errors} {guide}>
	{#snippet children({ describedBy, invalid })}
		<select
			{id}
			{name}
			class="input"
			bind:value
			aria-required={required || undefined}
			aria-invalid={invalid || undefined}
			aria-describedby={describedBy}
		>
			{#if !required}<option value="">{m.none()}</option>{/if}
			{#each options as option (option.value)}
				<option value={String(option.value)}>{option.label}</option>
			{/each}
		</select>
	{/snippet}
</FieldShell>
