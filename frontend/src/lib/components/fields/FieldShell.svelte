<script lang="ts">
	import type { Snippet } from 'svelte';

	/** Label above, control, hint, then the error under the field (§11.4). Ids tie them together. */
	let {
		id,
		label,
		required = false,
		hint,
		errors,
		children
	}: {
		id: string;
		label: string;
		required?: boolean;
		hint?: string;
		errors?: string[] | null;
		children: Snippet<[{ describedBy: string | undefined; invalid: boolean }]>;
	} = $props();

	const invalid = $derived(Boolean(errors?.length));
	const describedBy = $derived(
		[hint ? `${id}-hint` : '', invalid ? `${id}-error` : ''].filter(Boolean).join(' ') || undefined
	);
</script>

<div>
	<label class="label" for={id}>
		{label}{#if required}<span aria-hidden="true" class="text-danger-text"> *</span>{/if}
	</label>
	{@render children({ describedBy, invalid })}
	{#if hint}<p id="{id}-hint" class="hint">{hint}</p>{/if}
	{#if invalid}<p id="{id}-error" class="field-error">{errors?.join(' ')}</p>{/if}
</div>
