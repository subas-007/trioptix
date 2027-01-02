<script lang="ts">
	import { untrack } from 'svelte';
	import { fromAction } from 'svelte/attachments';
	import ArrowDown from '@lucide/svelte/icons/arrow-down';
	import ArrowUp from '@lucide/svelte/icons/arrow-up';
	import Archive from '@lucide/svelte/icons/archive';
	import ArchiveRestore from '@lucide/svelte/icons/archive-arrow-up';
	import Download from '@lucide/svelte/icons/download';
	import GripVertical from '@lucide/svelte/icons/grip-vertical';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Plus from '@lucide/svelte/icons/plus';
	import { enhance } from '$app/forms';
	import { beforeNavigate, goto } from '$app/navigation';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import FieldEditor from '#lib/components/FieldEditor.svelte';
	import InlineDrawer from '#lib/components/InlineDrawer.svelte';
	import { buildRows, moveRow, toDefinition, type Row } from '#lib/utils/customizer.ts';
	import { closeDrawer, drawers, toggleDrawer } from '#lib/utils/drawers.svelte.ts';
	import { typeLabel } from '#lib/utils/fieldHelp.ts';

	/**
	 * Admin → Form customizer (release 2, request 2). Every module's Add/Edit form, as one ordered list:
	 * rename and explain built-in fields, require or hide optional ones, add custom fields, reorder by
	 * dragging or with the arrow buttons, and archive instead of delete so old records keep their data.
	 */
	let { data, form } = $props();

	const initial = () => buildRows(data.builtins, data.schema?.definition.fields ?? []);
	let rows = $state<Row[]>(untrack(initial));
	let saved = $state(untrack(() => JSON.stringify(toDefinition(initial()))));
	// A new module or a save reloads the data: start again from what the server holds.
	$effect(() => {
		void data.module;
		void data.schema?.version;
		untrack(() => {
			rows = initial();
			saved = JSON.stringify(toDefinition(rows));
		});
	});
	const definition = $derived(JSON.stringify(toDefinition(rows)));
	const dirty = $derived(definition !== saved);
	const active = $derived(rows.map((r, i) => ({ r, i })).filter(({ r }) => !r.archived));
	const archived = $derived(rows.map((r, i) => ({ r, i })).filter(({ r }) => r.archived));
	let submitting = $state(false);
	let dragFrom = $state<number | null>(null);
	let dropAt = $state<number | null>(null);
	let announce = $state('');

	beforeNavigate((nav) => {
		if (dirty && !submitting && !confirm(m.fc_leave_unsaved())) nav.cancel();
	});

	const labelOf = (r: Row) => r.label.trim() || r.baseLabel;
	const ADD = 'fc-add';
	const editId = (r: Row) => `fc-edit-${r.fieldId}`;

	function blankRow(): Row {
		return {
			fieldId: '',
			builtin: false,
			baseLabel: '',
			label: '',
			type: 'text',
			platformRequired: false,
			required: false,
			placeholder: '',
			helpText: '',
			baseHint: '',
			options: [],
			rule: {},
			archived: false,
			isNew: true
		};
	}

	function replace(index: number, row: Row) {
		rows[index] = row;
	}

	/** Move among the visible (not archived) fields; the archived keep their place in the stored order. */
	function shift(index: number, by: -1 | 1) {
		const pos = active.findIndex((a) => a.i === index);
		const target = active[pos + by];
		const row = rows[index];
		if (!target || !row) return;
		rows = moveRow(rows, index, target.i);
		announce = m.fc_moved({ label: labelOf(row), position: pos + by + 1, total: active.length });
	}

	function onDrop(targetIndex: number) {
		const row = dragFrom === null ? undefined : rows[dragFrom];
		if (dragFrom !== null && row && dragFrom !== targetIndex) {
			rows = moveRow(rows, dragFrom, targetIndex);
			const pos = rows.filter((r) => !r.archived).indexOf(row);
			announce = m.fc_moved({ label: labelOf(row), position: pos + 1, total: active.length });
		}
		dragFrom = null;
		dropAt = null;
	}

	function toggleRequired(index: number) {
		const row = rows[index];
		if (!row || row.platformRequired) return;
		rows[index] = { ...row, required: !row.required };
	}

	function setArchived(index: number, value: boolean) {
		const row = rows[index];
		if (!row || row.platformRequired) return;
		if (row.isNew && value) {
			// Never saved: nothing to keep, so it simply goes.
			rows = rows.filter((_, i) => i !== index);
			return;
		}
		rows[index] = { ...row, archived: value };
		announce = value
			? m.fc_archived_done({ label: labelOf(row) })
			: m.fc_restored_done({ label: labelOf(row) });
	}

	const submit: NonNullable<Parameters<typeof enhance>[1]> = () => {
		submitting = true;
		return async ({ result, update }) => {
			await update({ reset: false });
			submitting = false;
			if (result.type === 'success') toast.success(m.fc_saved());
		};
	};

	const errors = $derived(form && 'errors' in form ? (form.errors as string[]) : null);
</script>

<div class="flex max-w-5xl flex-col gap-4">
	<section class="card flex flex-wrap items-end gap-4 p-4" aria-label={m.fc_module_picker()}>
		<div class="min-w-56">
			<label class="label" for="fc-module">{m.fc_module()}</label>
			<select
				id="fc-module"
				class="input"
				value={data.module}
				onchange={(e) => goto(`?module=${e.currentTarget.value}`)}
			>
				{#each data.modules as mod (mod.value)}<option value={mod.value}>{mod.label}</option>{/each}
			</select>
		</div>
		<p class="hint max-w-xl flex-1">{m.fc_intro()}</p>
		<a class="btn-secondary" href="/fe-api/form-schemas/{data.module}/" download="{data.module}-form.json">
			<Download aria-hidden="true" class="size-4" />
			{m.fc_export()}
		</a>
	</section>

	{#if errors}<ErrorBanner messages={errors} />{/if}

	<section class="card" aria-labelledby="fc-fields-heading">
		<div class="flex flex-wrap items-center gap-3 border-b border-border px-4 py-3">
			<h2 id="fc-fields-heading" class="flex-1 text-base font-semibold text-text">
				{m.fc_fields({ count: active.length })}
			</h2>
			<button
				type="button"
				class="btn-primary"
				aria-expanded={drawers.active === ADD}
				aria-controls={ADD}
				onclick={() => toggleDrawer(ADD)}
			>
				<Plus aria-hidden="true" class="size-4" />
				{m.fc_add_field()}
			</button>
		</div>
		<InlineDrawer id={ADD} title={m.fc_add_field()} description={m.fc_add_hint()}>
			{#snippet children({ close })}
				<FieldEditor
					row={blankRow()}
					taken={rows.map((r) => r.fieldId)}
					oncancel={close}
					onapply={(row) => {
						rows = [...rows, row];
						close();
						announce = m.fc_added({ label: labelOf(row) });
					}}
				/>
			{/snippet}
		</InlineDrawer>

		<p class="sr-only" aria-live="polite">{announce}</p>
		<ol class="divide-y divide-border" aria-label={m.fc_order_label()}>
			{#each active as { r, i }, pos (r.fieldId || `new-${i}`)}
				<li
					class={[
						'transition-colors',
						dropAt === i && dragFrom !== i && 'bg-primary-subtle',
						dragFrom === i && 'opacity-50'
					]}
					draggable="true"
					ondragstart={(e) => {
						dragFrom = i;
						e.dataTransfer?.setData('text/plain', r.fieldId);
					}}
					ondragover={(e) => {
						e.preventDefault();
						dropAt = i;
					}}
					ondragleave={() => dropAt === i && (dropAt = null)}
					ondrop={(e) => {
						e.preventDefault();
						onDrop(i);
					}}
					ondragend={() => {
						dragFrom = null;
						dropAt = null;
					}}
				>
					<div class="flex flex-wrap items-center gap-3 px-4 py-2">
						<span class="cursor-grab text-text-muted" title={m.fc_drag()} aria-hidden="true">
							<GripVertical class="size-4" />
						</span>
						<div class="min-w-48 flex-1">
							<p class="text-sm font-medium text-text">
								{labelOf(r)}
								{#if r.required}<span class="text-danger-text" aria-label={m.fc_required()}>*</span>{/if}
							</p>
							<p class="flex flex-wrap items-center gap-2 text-xs text-text-muted">
								<span class="rounded-sm bg-page px-1.5 py-0.5">
									{r.type === 'link' ? m.fc_type_link() : typeLabel(r.type)}
								</span>
								<span>{r.builtin ? m.fc_builtin() : m.fc_custom()}</span>
								<span class="font-mono">{r.fieldId || '—'}</span>
								{#if r.isNew}<span class="text-primary">{m.fc_unsaved_badge()}</span>{/if}
							</p>
						</div>
						<button
							type="button"
							role="switch"
							aria-checked={r.required}
							disabled={r.platformRequired}
							class="inline-flex cursor-pointer items-center gap-2 text-sm text-text disabled:cursor-not-allowed disabled:opacity-60"
							title={r.platformRequired ? m.fc_platform_required() : undefined}
							onclick={() => toggleRequired(i)}
						>
							<span
								class={[
									'relative inline-block h-5 w-9 rounded-full transition-colors',
									r.required ? 'bg-primary' : 'bg-border-input'
								]}
							>
								<span
									class={[
										'absolute top-0.5 size-4 rounded-full bg-surface shadow transition-all',
										r.required ? 'left-4.5' : 'left-0.5'
									]}
								></span>
							</span>
							<span>{m.fc_required()}<span class="sr-only">: {labelOf(r)}</span></span>
						</button>
						<div class="flex items-center gap-1">
							<button
								type="button"
								class="btn-ghost h-8"
								aria-label={m.fc_move_up({ label: labelOf(r) })}
								title={m.fc_move_up({ label: labelOf(r) })}
								disabled={pos === 0}
								onclick={() => shift(i, -1)}
							>
								<ArrowUp aria-hidden="true" class="size-4" />
							</button>
							<button
								type="button"
								class="btn-ghost h-8"
								aria-label={m.fc_move_down({ label: labelOf(r) })}
								title={m.fc_move_down({ label: labelOf(r) })}
								disabled={pos === active.length - 1}
								onclick={() => shift(i, 1)}
							>
								<ArrowDown aria-hidden="true" class="size-4" />
							</button>
							<button
								type="button"
								class="btn-ghost h-8"
								aria-label={m.fc_edit({ label: labelOf(r) })}
								title={m.fc_edit({ label: labelOf(r) })}
								aria-expanded={drawers.active === editId(r)}
								aria-controls={editId(r)}
								onclick={() => toggleDrawer(editId(r))}
							>
								<Pencil aria-hidden="true" class="size-4" />
							</button>
							{#if !r.platformRequired}
								<button
									type="button"
									class="btn-ghost h-8"
									aria-label={r.builtin
										? m.fc_hide({ label: labelOf(r) })
										: m.fc_archive({ label: labelOf(r) })}
									title={r.builtin ? m.fc_hide({ label: labelOf(r) }) : m.fc_archive({ label: labelOf(r) })}
									onclick={() => setArchived(i, true)}
								>
									<Archive aria-hidden="true" class="size-4" />
								</button>
							{/if}
						</div>
					</div>
					<InlineDrawer id={editId(r)} title={m.fc_edit({ label: labelOf(r) })}>
						{#snippet children({ close })}
							<FieldEditor
								row={r}
								taken={rows.filter((_, j) => j !== i).map((x) => x.fieldId)}
								oncancel={close}
								onapply={(row) => {
									replace(i, row);
									closeDrawer(editId(r));
								}}
							/>
						{/snippet}
					</InlineDrawer>
				</li>
			{/each}
		</ol>
	</section>

	{#if archived.length}
		<section class="card" aria-labelledby="fc-archived-heading">
			<h2 id="fc-archived-heading" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
				{m.fc_archived_title()}
			</h2>
			<p class="hint px-4 pt-3">{m.fc_archived_hint()}</p>
			<ul class="divide-y divide-border">
				{#each archived as { r, i } (r.fieldId)}
					<li class="flex items-center gap-3 px-4 py-2">
						<div class="flex-1">
							<p class="text-sm font-medium text-text">{labelOf(r)}</p>
							<p class="text-xs text-text-muted">
								{r.type === 'link' ? m.fc_type_link() : typeLabel(r.type)} · {r.builtin
									? m.fc_builtin_hidden()
									: m.fc_custom()}
							</p>
						</div>
						<button type="button" class="btn-secondary" onclick={() => setArchived(i, false)}>
							<ArchiveRestore aria-hidden="true" class="size-4" />
							{m.fc_restore()}<span class="sr-only"> {labelOf(r)}</span>
						</button>
					</li>
				{/each}
			</ul>
		</section>
	{/if}

	<form
		method="POST"
		action="?module={data.module}&/save"
		class={[
			'sticky bottom-0 z-20 flex items-center justify-end gap-2 rounded-lg border border-border bg-surface/95 px-4 py-3 shadow-[0_-2px_8px_rgb(12_26_58/0.06)] backdrop-blur',
			!dirty && 'opacity-80'
		]}
		{@attach fromAction(enhance, () => submit)}
	>
		<input type="hidden" name="module" value={data.module} />
		<input type="hidden" name="version" value={data.schema?.version ?? 0} />
		<input type="hidden" name="definition" value={definition} />
		<p class="mr-auto text-sm text-text-muted" role="status">
			{dirty ? m.fc_unsaved() : m.fc_all_saved()}
		</p>
		<button
			type="button"
			class="btn-secondary"
			disabled={!dirty || submitting}
			onclick={() => (rows = initial())}
		>
			{m.fc_discard()}
		</button>
		<button type="submit" class="btn-primary" disabled={!dirty || submitting}>
			{submitting ? m.saving() : m.fc_save()}
		</button>
	</form>
</div>
