<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { asLabel } from '#lib/utils/case.ts';
	import ConfirmModal from '#lib/components/Modals/ConfirmModal.svelte';
	import DetailView from '#lib/components/DetailView.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import InlineDrawer from '#lib/components/InlineDrawer.svelte';
	import ModelForm from '#lib/components/ModelForm.svelte';
	import { drawers, toggleDrawer } from '#lib/utils/drawers.svelte.ts';
	import { formatDuration } from '#lib/utils/format.ts';
	import { pointLabel } from '#lib/utils/bia.ts';
	import type { ApiObject, Ref } from '#lib/types.ts';
	import type { ScaleItem } from './+page.server.ts';

	/**
	 * R3-3 business impact analysis: the tolerance and time points, then one row per primary asset
	 * with its impact at each point, the maximum tolerable downtime and the gaps against its
	 * recovery objectives.
	 */
	let { data, form } = $props();

	const DRAWER = 'bia-asset-drawer';
	const OBJECTIVES = ['rto', 'rpo', 'mtd'] as const;
	const OBJECTIVE_LABEL = { rto: () => m.f_rto(), rpo: () => m.f_rpo(), mtd: () => m.f_mtd() };

	type Objective = { objective: (typeof OBJECTIVES)[number]; seconds: number; gap: boolean };

	const scale = $derived((data.obj.impact_scale ?? []) as ScaleItem[]);
	const points = $derived(((data.obj.time_points ?? []) as number[]).toSorted((a, b) => a - b));
	const tolerance = $derived(data.obj.tolerance as number | null);
	const rights = $derived((data.obj.permissions ?? {}) as Record<string, boolean>);
	const actionError = $derived(form && 'actionError' in form ? String(form.actionError) : null);
	const gaps = $derived((data.rows ?? []).filter((r) => r.gap).length);

	let removeOpen = $state(false);
	let removeRow = $state<ApiObject | null>(null);
	let removeForm = $state<HTMLFormElement>();

	function downtime(row: ApiObject): string {
		const state = String(row.tolerance_state);
		const seconds = row.tolerable_downtime as number | null;
		if (state === 'reached') {
			return seconds === 0 ? m.bia_under({ point: pointLabel(points[0] ?? 0) }) : pointLabel(seconds ?? 0);
		}
		if (state === 'not_reached') return m.bia_beyond({ point: pointLabel(points.at(-1) ?? 0) });
		if (state === 'not_rated') return m.bia_not_rated();
		return m.bia_no_tolerance();
	}

	function objective(row: ApiObject, kind: Objective['objective']): Objective | undefined {
		return (row.objectives as Objective[]).find((o) => o.objective === kind);
	}

	function impactOf(row: ApiObject, point: number): number {
		const value = (row.impacts as Record<string, number>)[String(point)];
		return typeof value === 'number' ? value : -1;
	}

	const saved = (text: string) => () => () => {
		return async ({
			result,
			update
		}: {
			result: { type: string };
			update: (options?: { reset?: boolean }) => Promise<void>;
		}) => {
			if (result.type === 'success') toast.success(text);
			// The selects belong to the row's form: a reset would show every cell as not rated.
			await update({ reset: false });
		};
	};
</script>

{#key data.obj.id}
	<DetailView urlModel="business-impact-analyses" obj={data.obj} choices={data.choices}>
		{#snippet actions()}
			<a class="btn-secondary" href="/fe-api/business-impact-analyses/{data.obj.id}/export/xlsx/" download>
				{m.bia_export()}
			</a>
			{#if data.createForm}
				<button
					type="button"
					class="btn-secondary"
					aria-expanded={drawers.active === DRAWER}
					aria-controls={DRAWER}
					onclick={() => toggleDrawer(DRAWER)}
				>
					{m.bia_add_asset()}
				</button>
			{/if}
		{/snippet}

		{#if actionError}
			<ErrorBanner messages={actionError} />
		{/if}

		<section aria-labelledby="bia-settings" class="card p-4">
			<h2 id="bia-settings" class="text-base font-semibold text-text">{m.bia_settings_title()}</h2>
			<p class="mt-1 text-sm text-text-muted">{m.bia_settings_hint()}</p>
			{#if rights.change}
				<form
					method="POST"
					action="?/settings"
					class="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)_auto] sm:items-end"
					{@attach fromAction(enhance, saved(m.updated()))}
				>
					<div class="flex flex-col gap-1">
						<label for="bia-tolerance" class="text-sm font-medium text-text">{m.bia_tolerance()}</label>
						<select
							id="bia-tolerance"
							name="tolerance"
							class="input"
							value={tolerance === null ? '' : String(tolerance)}
						>
							<option value="">{m.bia_tolerance_none()}</option>
							{#each scale as item (item.id)}
								<option value={String(item.id)}>{item.name}</option>
							{/each}
						</select>
					</div>
					<div class="flex flex-col gap-1">
						<label for="bia-points" class="text-sm font-medium text-text">{m.bia_points()}</label>
						<input
							id="bia-points"
							name="points"
							class="input"
							aria-describedby="bia-points-hint"
							value={points.map((p) => String(Math.round((p / 3600) * 100) / 100)).join(', ')}
						/>
						<p id="bia-points-hint" class="text-xs text-text-muted">{m.bia_points_hint()}</p>
					</div>
					<button type="submit" class="btn-primary sm:mb-5">{m.save()}</button>
				</form>
			{:else}
				<dl class="mt-4 grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
					<div>
						<dt class="text-text-muted">{m.bia_tolerance()}</dt>
						<dd class="text-text">
							{tolerance === null ? m.bia_tolerance_none() : (scale[tolerance]?.name ?? tolerance)}
						</dd>
					</div>
					<div>
						<dt class="text-text-muted">{m.bia_points()}</dt>
						<dd class="text-text">{points.map(pointLabel).join(', ')}</dd>
					</div>
				</dl>
			{/if}
		</section>

		<section aria-labelledby="bia-grid" class="card min-w-0">
			<div class="flex flex-wrap items-baseline justify-between gap-2 border-b border-border px-4 py-3">
				<h2 id="bia-grid" class="text-base font-semibold text-text">{m.bia_grid_title()}</h2>
				{#if data.rows}
					<p class="text-sm text-text-muted">
						{m.bia_summary({ assets: data.rows.length, gaps })}
					</p>
				{/if}
			</div>
			{#if data.createForm}
				<InlineDrawer id={DRAWER} title={m.bia_add_asset()}>
					{#snippet children({ close })}
						<ModelForm
							urlModel="asset-assessments"
							mode="create"
							data={data.createForm!}
							action="?/create"
							choices={data.choices}
							refs={{ [String(data.obj.id)]: String(data.obj.name) }}
							sticky
							oncancel={close}
							onsaved={(msg) => {
								close();
								toast.success(msg.text);
							}}
						/>
					{/snippet}
				</InlineDrawer>
			{/if}
			{#if !data.rows}
				<div class="p-4">
					<ErrorBanner messages={m.load_failed()} onretry={() => goto(page.url.href, { refreshAll: true })} />
				</div>
			{:else if data.rows.length === 0}
				<EmptyState title={m.bia_empty()} body={m.bia_empty_body()} />
			{:else}
				<div class="relative overflow-x-auto">
					<table class="w-full text-left text-sm">
						<caption class="sr-only">{m.bia_grid_caption()}</caption>
						<thead class="border-b border-border bg-page text-text-muted">
							<tr>
								<th scope="col" class="h-10 px-4 font-medium">{asLabel(m.model_asset())}</th>
								{#each points as point (point)}
									<th scope="col" class="h-10 px-2 font-medium whitespace-nowrap">{pointLabel(point)}</th>
								{/each}
								<th scope="col" class="h-10 px-4 font-medium">{m.bia_mtd()}</th>
								{#each OBJECTIVES as kind (kind)}
									<th scope="col" class="h-10 px-2 font-medium">{OBJECTIVE_LABEL[kind]()}</th>
								{/each}
								{#if data.canRate || data.canRemove}
									<th scope="col" class="sticky right-0 h-10 bg-page px-4 font-medium">
										<span class="sr-only">{m.actions()}</span>
									</th>
								{/if}
							</tr>
						</thead>
						<tbody>
							{#each data.rows as row (row.id)}
								{@render gridRow(row, row.asset as Ref)}
							{/each}
						</tbody>
					</table>
				</div>
				<p class="border-t border-border px-4 py-3 text-sm text-text-muted">{m.bia_grid_note()}</p>
			{/if}
		</section>
	</DetailView>
{/key}

{#snippet gridRow(row: ApiObject, asset: Ref)}
	<tr class="border-b border-border last:border-0">
		<th scope="row" class="h-11 px-4 font-medium">
			<a class="link" href="/assets/{asset.id}">{asset.str}</a>
		</th>
		{#each points as point (point)}
			{@render impactCell(row, asset, point, impactOf(row, point))}
		{/each}
		<td class="h-11 px-4 whitespace-nowrap text-text">{downtime(row)}</td>
		{#each OBJECTIVES as kind (kind)}
			{@render objectiveCell(objective(row, kind))}
		{/each}
		{#if data.canRate || data.canRemove}
			<td class="sticky right-0 h-11 bg-surface px-4 text-right whitespace-nowrap">
				{#if data.canRate}
					<form
						id="rate-{row.id}"
						method="POST"
						action="?/rate"
						class="inline"
						{@attach fromAction(enhance, saved(m.updated()))}
					>
						<input type="hidden" name="row" value={row.id} />
						<button type="submit" class="btn-secondary h-8" aria-label="{m.save()} {asset.str}">
							{m.save()}
						</button>
					</form>
				{/if}
				{#if data.canRemove}
					<button
						type="button"
						class="btn-ghost h-8 text-danger-text hover:text-danger-text"
						aria-label="{m.remove()} {asset.str}"
						onclick={() => {
							removeRow = row;
							removeOpen = true;
						}}
					>
						{m.remove()}
					</button>
				{/if}
			</td>
		{/if}
	</tr>
{/snippet}

{#snippet impactCell(row: ApiObject, asset: Ref, point: number, value: number)}
	<td class="h-11 px-2">
		{#if data.canRate}
			<select
				form="rate-{row.id}"
				name="p_{point}"
				class="input h-8 min-w-24"
				aria-label={m.bia_cell_label({ asset: asset.str, point: pointLabel(point) })}
				value={String(value)}
			>
				<option value="-1">{m.bia_unrated()}</option>
				{#each scale as item (item.id)}
					<option value={String(item.id)}>{item.name}</option>
				{/each}
			</select>
		{:else}
			<span
				class={value >= 0 && tolerance !== null && value >= tolerance
					? 'font-semibold text-danger-text'
					: 'text-text'}
			>
				{value >= 0 ? (scale[value]?.name ?? value) : m.bia_unrated()}
			</span>
		{/if}
	</td>
{/snippet}

{#snippet objectiveCell(o: Objective | undefined)}
	<td class="h-11 px-2 whitespace-nowrap">
		{#if !o}
			<span class="text-text-muted">{m.none()}</span>
		{:else if o.gap}
			<span class="font-semibold text-danger-text">{formatDuration(o.seconds)} · {m.bia_gap()}</span>
		{:else}
			<span class="text-text">{formatDuration(o.seconds)}</span>
		{/if}
	</td>
{/snippet}

<form
	method="POST"
	action="?/removeRow"
	class="hidden"
	bind:this={removeForm}
	{@attach fromAction(enhance, saved(m.bia_removed()))}
>
	<input type="hidden" name="row" value={removeRow?.id ?? ''} />
</form>
<ConfirmModal
	bind:open={removeOpen}
	title={m.bia_remove_title()}
	body={m.bia_remove_body()}
	confirmLabel={m.remove()}
	onconfirm={() => removeForm?.requestSubmit()}
/>
