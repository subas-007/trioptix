<script lang="ts">
	import FieldShell from './FieldShell.svelte';

	let {
		name,
		label,
		value = $bindable(),
		errors,
		hint,
		required = false,
		min,
		max
	}: {
		name: string;
		label: string;
		value?: number;
		errors?: string[] | null;
		hint?: string;
		required?: boolean;
		min?: number;
		max?: number;
	} = $props();
	// Unique per instance: a dialog field never shares an id with the page form behind it (D-17).
	const uid = $props.id();
	const id = $derived(`f-${name}-${uid}`);
</script>

<FieldShell {id} {label} {required} {hint} {errors}>
	{#snippet children({ describedBy, invalid })}
		<input
			{id}
			{name}
			type="number"
			inputmode="numeric"
			class="input"
			{min}
			{max}
			bind:value
			aria-required={required || undefined}
			aria-invalid={invalid || undefined}
			aria-describedby={describedBy}
		/>
	{/snippet}
</FieldShell>
