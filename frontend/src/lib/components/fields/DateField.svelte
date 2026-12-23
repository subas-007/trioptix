<script lang="ts">
	import FieldShell from './FieldShell.svelte';

	/** An ISO date (`YYYY-MM-DD`, Spec §7.12) through the shared field shell (Spec §11.2 `DateField`). */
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
		value?: string | null;
		errors?: string[] | null;
		hint?: string;
		required?: boolean;
		min?: string;
		max?: string;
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
			type="date"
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
