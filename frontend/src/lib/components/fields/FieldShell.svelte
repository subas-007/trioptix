<script lang="ts">
	import type { Snippet } from 'svelte';
	import Info from '@lucide/svelte/icons/info';
	import { m } from '#lib/paraglide/messages.js';
	import type { FieldGuide } from '#lib/utils/fieldHelp.ts';
	import { useFieldHelp } from '#lib/utils/fieldHelpState.svelte.ts';

	/**
	 * Label above, control, hint, then the error under the field (§11.4). Ids tie them together.
	 * Field Help (release 2, request 3): ON shows the expected type as a badge, the help text, the
	 * format and the checks before Save; OFF keeps the label and puts the help behind an (i).
	 */
	let {
		id,
		label,
		required = false,
		hint,
		errors,
		guide,
		children
	}: {
		id: string;
		label: string;
		required?: boolean;
		hint?: string;
		errors?: string[] | null;
		guide?: FieldGuide;
		children: Snippet<[{ describedBy: string | undefined; invalid: boolean }]>;
	} = $props();

	const help = useFieldHelp();
	const invalid = $derived(Boolean(errors?.length));
	const hasHelp = $derived(Boolean(hint || guide?.format || guide?.example));
	const describedBy = $derived(
		[hasHelp ? `${id}-hint` : '', invalid ? `${id}-error` : ''].filter(Boolean).join(' ') || undefined
	);
	const formatLine = $derived(
		[
			guide?.format ? m.fh_format({ format: guide.format }) : '',
			guide?.example ? m.fh_example({ example: guide.example }) : ''
		]
			.filter(Boolean)
			.join(' · ')
	);
</script>

<div>
	<div class="mb-1 flex flex-wrap items-center gap-x-2 gap-y-1">
		<label class="text-sm font-medium text-text" for={id}>
			{label}{#if required}<span aria-hidden="true" class="text-danger-text"> *</span>{/if}
		</label>
		{#if help.on && guide}
			<span
				class="inline-flex h-5 items-center rounded-sm border border-border bg-page px-1.5 font-mono text-[0.6875rem] text-text-muted"
				data-field-type
			>
				<span class="sr-only">{m.fh_expects()} </span>{guide.badge}
			</span>
		{:else if !help.on && hasHelp}
			<span class="group relative inline-flex">
				<button
					type="button"
					class="inline-flex size-5 cursor-help items-center justify-center rounded-full text-text-muted hover:text-text"
					aria-label={m.fh_about({ label })}
					aria-describedby="{id}-hint"
				>
					<Info aria-hidden="true" class="size-3.5" />
				</button>
				<span
					id="{id}-hint"
					role="tooltip"
					class="invisible absolute bottom-full left-0 z-30 mb-1 w-64 rounded-md border border-border bg-surface p-2 text-xs text-text opacity-0 shadow-raised transition-opacity group-focus-within:visible group-focus-within:opacity-100 group-hover:visible group-hover:opacity-100"
				>
					{#if guide}<span class="block font-medium">{guide.badge}</span>{/if}
					{#if hint}<span class="block">{hint}</span>{/if}
					{#if formatLine}<span class="block text-text-muted">{formatLine}</span>{/if}
				</span>
			</span>
		{/if}
	</div>
	{@render children({ describedBy, invalid })}
	{#if help.on && hasHelp}
		<div id="{id}-hint" class="hint flex flex-col gap-0.5" data-field-help>
			{#if hint}<p>{hint}</p>{/if}
			{#if formatLine}<p class="text-xs">{formatLine}</p>{/if}
		</div>
	{/if}
	{#if help.on && guide?.rules.length && !invalid}
		<p class="mt-1 text-xs text-text-muted" data-field-rules>
			<span class="sr-only">{m.fh_checks()} </span>{guide.rules.join(' · ')}
		</p>
	{/if}
	{#if invalid}<p id="{id}-error" class="field-error">{errors?.join(' ')}</p>{/if}
</div>
