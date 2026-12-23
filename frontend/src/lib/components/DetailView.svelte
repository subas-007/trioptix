<script lang="ts">
	import type { Snippet } from 'svelte';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import { goto } from '$app/navigation';
	import { m } from '#lib/paraglide/messages.js';
	import { getModel, labelOf, type ColumnDef, type UrlModel } from '#lib/utils/crud.ts';
	import { formatValue, valueAt } from '#lib/utils/format.ts';
	import { applySchema, type FormSchema } from '#lib/utils/formSchema.ts';
	import type { RiskLevel } from '#lib/utils/risk.ts';
	import RiskLevelChip from './RiskLevelChip.svelte';
	import StatusBadge from './StatusBadge.svelte';
	import type { ApiObject, Choice } from '#lib/types.ts';
	import DeleteConfirmModal from './Modals/DeleteConfirmModal.svelte';

	/**
	 * The generic detail (Spec §11.2): fields by registry; Edit/Delete only with the object's rights.
	 * UI review 2026-12-23: the status sits by the heading, filled fields run in two columns (long
	 * text across both), and empty fields fold away under one line.
	 */
	let {
		urlModel,
		obj,
		choices = {},
		actions,
		children,
		schema = null
	}: {
		urlModel: UrlModel;
		obj: ApiObject;
		choices?: Record<string, Choice[]>;
		/** The module's form definition (release 2): new labels and the custom fields' values. */
		schema?: FormSchema | null;
		/** Extra buttons beside Edit/Delete (e.g. deactivate). */
		actions?: Snippet;
		/** Related tables below the fields. */
		children?: Snippet;
	} = $props();

	const def = $derived(applySchema(getModel(urlModel)!, schema));
	const name = $derived(labelOf(def, obj));
	let deleteOpen = $state(false);

	/** Fields whose text runs long: they take the whole width. */
	const LONG = new Set(['description', 'observation', 'annotation', 'justification']);

	function isEmpty(col: ColumnDef): boolean {
		const v = valueAt(obj, col.field);
		return v === null || v === undefined || v === '' || (Array.isArray(v) && v.length === 0);
	}

	const statusCol = $derived(def.detail.find((c) => c.field === 'status' && c.kind === 'choice'));
	const filled = $derived(def.detail.filter((c) => c !== statusCol && !isEmpty(c)));
	const empty = $derived(def.detail.filter((c) => c !== statusCol && isEmpty(c)));
	const flagged = (col: ColumnDef) => Boolean(col.danger && obj[col.danger.field]);
</script>

<div class="flex flex-col gap-6">
	<section aria-labelledby="detail-heading" class="card">
		<div class="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
			<div class="flex flex-1 items-center gap-3">
				<h2 id="detail-heading" class="text-base font-semibold text-text">{m.detail_fields()}</h2>
				{#if statusCol && !isEmpty(statusCol)}
					<span class="sr-only">{statusCol.label()}:</span>
					<StatusBadge
						value={valueAt(obj, statusCol.field)}
						label={formatValue(statusCol, valueAt(obj, statusCol.field), choices)}
					/>
				{/if}
			</div>
			{@render actions?.()}
			{#if obj.permissions?.change}
				<a class="btn-primary" href="/{urlModel}/{obj.id}/edit">
					<Pencil aria-hidden="true" class="size-4" />{m.edit()}
				</a>
			{/if}
			{#if obj.permissions?.delete}
				<button
					type="button"
					class="btn-ghost text-danger-text hover:bg-critical-bg hover:text-danger-text"
					onclick={() => (deleteOpen = true)}
				>
					<Trash2 aria-hidden="true" class="size-4" />{m.action_delete()}
				</button>
			{/if}
		</div>

		<dl class="grid grid-cols-1 gap-x-8 px-4 py-2 lg:grid-cols-2">
			{#each filled as col (col.field)}
				{@render field(col)}
			{/each}
		</dl>

		{#if empty.length}
			<details class="group border-t border-border">
				<summary
					class="flex h-10 cursor-pointer list-none items-center gap-2 px-4 text-sm text-text-muted hover:text-text"
				>
					<ChevronRight aria-hidden="true" class="size-4 transition-transform group-open:rotate-90" />
					{m.detail_empty_fields({ count: empty.length })}
				</summary>
				<dl class="grid grid-cols-1 gap-x-8 px-4 pb-2 lg:grid-cols-2">
					{#each empty as col (col.field)}
						{@render field(col)}
					{/each}
				</dl>
			</details>
		{/if}
	</section>

	{@render children?.()}
</div>

{#snippet field(col: ColumnDef)}
	<div
		class={[
			'grid grid-cols-1 gap-1 border-b border-border py-3 sm:grid-cols-[11rem_1fr] sm:gap-4',
			LONG.has(col.field) && 'lg:col-span-2'
		]}
	>
		<dt class="text-sm font-medium text-text-muted">{col.label()}</dt>
		<dd
			class="text-sm break-words whitespace-pre-line {flagged(col)
				? 'font-medium text-danger-text'
				: 'text-text'}"
		>
			{#if col.kind === 'link' && typeof obj[col.field] === 'string' && obj[col.field]}
				<a class="link" href={String(obj[col.field])} target="_blank" rel="noopener noreferrer">
					{obj[col.field]}
				</a>
			{:else if col.kind === 'risk'}
				<RiskLevelChip level={valueAt(obj, col.field) as RiskLevel | null} />
			{:else}
				{formatValue(col, valueAt(obj, col.field), choices)}
			{/if}
			{#if flagged(col)}
				<span class="ml-1">({col.danger?.label()})</span>
			{/if}
		</dd>
	</div>
{/snippet}

<DeleteConfirmModal
	bind:open={deleteOpen}
	endpoint={def.endpoint}
	id={obj.id}
	{name}
	confirmByName={def.confirmByName}
	ondeleted={() => goto(`/${urlModel}`)}
/>
