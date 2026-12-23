<script lang="ts">
	import Info from '@lucide/svelte/icons/info';
	import { m } from '#lib/paraglide/messages.js';
	import { useFieldHelp } from '#lib/utils/fieldHelpState.svelte.ts';

	let {
		name,
		label,
		checked = $bindable(false),
		errors,
		hint
	}: { name: string; label: string; checked?: boolean; errors?: string[] | null; hint?: string } = $props();
	// Unique per instance: a dialog field never shares an id with the page form behind it (D-17).
	const uid = $props.id();
	const id = $derived(`f-${name}-${uid}`);
	const invalid = $derived(Boolean(errors?.length));
	// Field Help OFF (release 2): the hint moves behind an (i), still read with the checkbox.
	const help = useFieldHelp();
</script>

<div>
	<div class="flex items-center gap-2">
		<input
			{id}
			{name}
			type="checkbox"
			class="size-4 rounded-sm border-border-input accent-primary"
			bind:checked
			aria-invalid={invalid || undefined}
			aria-describedby={[hint ? `${id}-hint` : '', invalid ? `${id}-error` : ''].filter(Boolean).join(' ') ||
				undefined}
		/>
		<label class="text-sm font-medium text-text" for={id}>{label}</label>
		{#if hint && !help.on}
			<span class="text-text-muted" title={hint} aria-label={m.fh_about({ label })} role="img">
				<Info aria-hidden="true" class="size-3.5" />
			</span>
		{/if}
	</div>
	{#if hint}<p id="{id}-hint" class={help.on ? 'hint' : 'sr-only'}>{hint}</p>{/if}
	{#if invalid}<p id="{id}-error" class="field-error">{errors?.join(' ')}</p>{/if}
</div>
