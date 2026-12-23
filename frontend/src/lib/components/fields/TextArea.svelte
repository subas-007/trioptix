<script lang="ts">
	import FieldShell from './FieldShell.svelte';

	let {
		name,
		label,
		value = $bindable(''),
		errors,
		hint,
		required = false
	}: {
		name: string;
		label: string;
		value?: unknown;
		errors?: string[] | null;
		hint?: string;
		required?: boolean;
	} = $props();
	// Unique per instance: a dialog field never shares an id with the page form behind it (D-17).
	const uid = $props.id();
	const id = $derived(`f-${name}-${uid}`);
</script>

<FieldShell {id} {label} {required} {hint} {errors}>
	{#snippet children({ describedBy, invalid })}
		<textarea
			{id}
			{name}
			rows="4"
			class="input h-auto py-2"
			bind:value
			aria-required={required || undefined}
			aria-invalid={invalid || undefined}
			aria-describedby={describedBy}></textarea>
	{/snippet}
</FieldShell>
